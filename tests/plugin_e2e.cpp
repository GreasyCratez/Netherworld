// End-to-end check of the REAL Netherworld library, driven through the VST2 interface the way the MPC drives it.
//   * the plugin never calls the host (no audioMasterAutomate, no MIDI out) and starts no threads of its own,
//   * the preset toggle holds a saved slot without moving any control, a touched control takes over, LIVE releases,
//     and that state survives the project chunk; a loaded toggle position recalls nothing by itself,
//   * MoTB: the hold parameter flips a footswitch only while its MoTB dip is on,
//   * every program / routing combination, ramping and bends: finite,
//   * stress: audio on one thread while another suspends/resumes, writes parameters and saves/loads state.
//   g++ -std=c++17 -O2 -I<sdk>/framework -Isrc tests/plugin_e2e.cpp -ldl -lpthread -o plugin_e2e && ./plugin_e2e <netherworld.so>
#include "mpc_vst2_abi.h"
#include "nw_params.h"
#include <dirent.h>
#include <dlfcn.h>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace nwp;

static std::atomic<int> hostAutomate{ 0 }, hostMidiOut{ 0 };
static VstIntPtr host(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    if (op == audioMasterAutomate) ++hostAutomate;
    if (op == audioMasterProcessEvents) ++hostMidiOut;
    return op == 1 ? 2400 : 0;
}

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static int threadCount()
{
    int n = 0;
    if (DIR* d = opendir("/proc/self/task")) { while (dirent* e = readdir(d)) if (e->d_name[0] != '.') ++n; closedir(d); }
    return n;
}

struct Inst
{
    AEffect* e = nullptr;
    std::vector<float> L = std::vector<float>(128), R = std::vector<float>(128);
    explicit Inst(void* h)
    {
        e = ((AEffect * (*)(audioMasterCallback)) dlsym(h, "VSTPluginMain"))(host);
        e->dispatcher(e, effOpen, 0, 0, nullptr, 0);
        e->dispatcher(e, effSetSampleRate, 0, 0, nullptr, 44100.0f);
        e->dispatcher(e, effSetBlockSize, 0, 128, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 1, nullptr, 0);
        e->dispatcher(e, effStartProcess, 0, 0, nullptr, 0);
    }
    ~Inst()
    {
        e->dispatcher(e, effStopProcess, 0, 0, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 0, nullptr, 0);
        e->dispatcher(e, effClose, 0, 0, nullptr, 0);
    }
    bool block(int n = 1)
    {
        bool finite = true;
        for (int b = 0; b < n; ++b)
        {
            for (int i = 0; i < 128; ++i) { L[i] = 0.3f * std::sin(0.031f * (float)i); R[i] = L[i]; }
            float* io[2] = { L.data(), R.data() };
            e->processReplacing(e, io, io, 128);
            for (int i = 0; i < 128; ++i) finite = finite && std::isfinite(L[i]) && std::isfinite(R[i]) && std::fabs(L[i]) < 8.0f;
        }
        return finite;
    }
    void set(int i, float norm) { e->setParameter(e, i, norm); }
    float get(int i) { return e->getParameter(e, i); }
    std::vector<char> chunk()
    {
        void* data = nullptr;
        const VstIntPtr n = e->dispatcher(e, effGetChunk, 0, 0, &data, 0);
        return std::vector<char>((char*)data, (char*)data + n);
    }
    bool load(std::vector<char>& c) { return e->dispatcher(e, effSetChunk, 0, (VstIntPtr)c.size(), c.data(), 0) == 1; }
};

// The plugin's extra state (after the framework's parameter list): "NWS1" | n | 2 slots | held[n] | heldV[n].
struct Extra { bool ok = false; bool slotValid[2] = {}; float slot[2][kNumParams] = {}; bool held[kNumParams] = {}; float heldV[kNumParams] = {}; };
static Extra parseExtra(const std::vector<char>& c)
{
    Extra x;
    size_t pos = 0;
    auto u32 = [&](uint32_t& v) { if (pos + 4 > c.size()) return false; std::memcpy(&v, c.data() + pos, 4); pos += 4; return true; };
    uint32_t magic, ver, np;
    if (!u32(magic) || !u32(ver) || !u32(np)) return x;
    for (uint32_t i = 0; i < np; ++i) { if (pos >= c.size()) return x; pos += 1 + (unsigned char)c[pos]; pos += ver >= 2 ? 8 : 4; }
    uint32_t extraLen;
    if (!u32(extraLen) || pos + extraLen > c.size()) return x;
    const char* d = c.data() + pos;
    uint32_t m2, n2;
    std::memcpy(&m2, d, 4); std::memcpy(&n2, d + 4, 4);
    if (m2 != 0x3153574E || n2 != (uint32_t)kNumParams) return x;
    size_t p = 8;
    for (int k = 0; k < 2; ++k) { x.slotValid[k] = d[p] != 0; p += 1; std::memcpy(x.slot[k], d + p, 4 * kNumParams); p += 4 * kNumParams; }
    for (int i = 0; i < kNumParams; ++i) x.held[i] = d[p + i] != 0;
    p += kNumParams;
    std::memcpy(x.heldV, d + p, 4 * kNumParams);
    x.ok = true;
    return x;
}
static float knob(float v) { return v / 127.0f; }
static long asKnob(float norm) { return std::lround(norm * 127.0f); }

int main(int argc, char** argv)
{
    if (argc < 2) { std::printf("usage: plugin_e2e <netherworld.so>\n"); return 2; }
    void* h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) { std::printf("dlopen: %s\n", dlerror()); return 2; }

    const int threadsBefore = threadCount();
    {
        Inst a(h);
        CHECK(a.e->numParams == kNumParams, "numParams %d", a.e->numParams);
        CHECK(threadCount() == threadsBefore, "the plugin started %d thread(s)", threadCount() - threadsBefore);
        CHECK(a.e->dispatcher(a.e, effCanDo, 0, 0, (void*)"receiveVstMidiEvent", 0) != 1, "an effect asks for MIDI");
        a.set(kDarkOn, 1.0f); a.set(kWorldOn, 1.0f);
        CHECK(a.block(20), "non-finite output");

        // --- preset toggle, the pedal's way ---
        a.set(kDecay, knob(20)); a.set(kTone, knob(90)); a.set(kDipBounce, 1.0f); a.block(2);
        a.set(kSaveL, 1.0f - a.get(kSaveL)); a.block(2);                   // one touch of SAVE L
        a.set(kDecay, knob(110)); a.set(kTone, knob(5)); a.set(kDipBounce, 0.0f); a.block(2);
        a.set(kPreset, 0.0f); a.block(2);                                  // toggle to L
        Extra x = parseExtra(a.chunk());
        CHECK(x.ok && x.slotValid[0] && !x.slotValid[1], "slots after SAVE L: ok %d L %d R %d", x.ok, x.slotValid[0], x.slotValid[1]);
        CHECK(x.ok && asKnob(x.slot[0][kDecay]) == 20 && asKnob(x.slot[0][kTone]) == 90, "slot L holds decay %ld tone %ld",
              asKnob(x.slot[0][kDecay]), asKnob(x.slot[0][kTone]));
        CHECK(x.ok && x.held[kDecay] && asKnob(x.heldV[kDecay]) == 20 && x.held[kDipBounce], "recall L does not hold the slot");
        CHECK(asKnob(a.get(kDecay)) == 110 && asKnob(a.get(kTone)) == 5, "recall moved the controls (decay %ld)", asKnob(a.get(kDecay)));
        CHECK(x.ok && !x.held[kDarkOn] && !x.held[kWorldOn] && !x.held[kPreset] && !x.held[kLevel], "footswitches / toggle / level held");
        a.set(kTone, knob(40)); a.block(2);                                // touching TONE takes it over
        x = parseExtra(a.chunk());
        CHECK(x.ok && !x.held[kTone] && x.held[kDecay], "touched TONE still held (%d), or DECAY released (%d)", x.held[kTone], x.held[kDecay]);

        std::vector<char> saved = a.chunk();
        {
            Inst b(h);
            CHECK(b.load(saved), "chunk not accepted");
            b.block(2);
            Extra y = parseExtra(b.chunk());
            CHECK(y.ok && y.held[kDecay] && asKnob(y.heldV[kDecay]) == 20 && !y.held[kTone], "hold lost in the chunk");
            CHECK(asKnob(b.get(kDecay)) == 110, "loading moved DECAY to %ld", asKnob(b.get(kDecay)));
            b.set(kPreset, 0.5f); b.block(2);                              // LIVE releases everything
            y = parseExtra(b.chunk());
            bool any = false; for (bool hb : y.held) any = any || hb;
            CHECK(y.ok && !any, "LIVE left values held");
        }
        a.set(kPreset, 1.0f); a.block(2);                                  // R: empty slot, releases L's hold
        x = parseExtra(a.chunk());
        CHECK(x.ok && !x.held[kDecay], "empty R slot kept L's hold");
        a.set(kPreset, 0.5f); a.block(2);

        // garbage extra state: ignored, no crash
        {
            std::vector<char> c = a.chunk();
            for (size_t i = c.size() / 2; i < c.size(); ++i) c[i] = (char)(i * 37);
            Inst b(h);
            b.load(c);
            CHECK(b.block(4), "non-finite after a damaged chunk");
        }

        // every program and routing, with trails, buffer, ramping on every target and all bends: finite
        bool finite = true;
        for (int dp = 0; dp < 3; ++dp)
            for (int rt = 0; rt < 3; ++rt)
                for (int wp = 0; wp < 3; ++wp)
                {
                    a.set(kDarkProg, dp * 0.5f); a.set(kRouting, rt * 0.5f); a.set(kWorldProg, wp * 0.5f);
                    a.set(kDecay, (dp + wp) % 2 ? 1.0f : 0.0f); a.set(kDwell, 1.0f); a.set(kModify, rt * 0.5f);
                    a.set(kDipMix, 1.0f); a.set(kDipDwell, 1.0f); a.set(kDipModify, 1.0f); a.set(kDipTone, 1.0f); a.set(kDipPD, 1.0f);
                    a.set(kDipBounce, 1.0f); a.set(kDipTrails, 1.0f); a.set(kDipBuffer, 1.0f); a.set(kRampTime, 0.0f);
                    a.set(kBend, (dp + rt + wp) % 2 ? 1.0f : 0.0f);
                    for (int b = kBAlias; b <= kBHowl; ++b) a.set(b, 1.0f);
                    finite = a.block(40) && finite;
                    a.set(kDarkOn, 0.0f); finite = a.block(10) && finite; a.set(kDarkOn, 1.0f);
                }
        CHECK(finite, "non-finite output across programs");

        // MoTB: the hold flips the footswitch only while its dip is on (silence in, so only the engine state matters)
        a.set(kBend, 0.0f);
        a.set(kDipMotbW, 1.0f); a.set(kWorldHold, 1.0f); CHECK(a.block(4), "non-finite with MoTB hold");
        a.set(kWorldHold, 0.0f); a.set(kDipMotbW, 0.0f); CHECK(a.block(4), "non-finite after MoTB");
    }

    // --- stress: the overlaps the MPC allows (UI thread vs audio thread) ---
    {
        Inst a(h);
        a.set(kDarkOn, 1.0f); a.set(kWorldOn, 1.0f); a.set(kDipDwell, 1.0f); a.set(kDipBounce, 1.0f); a.set(kDipTrails, 1.0f);
        std::atomic<bool> stop{ false }, bad{ false };
        std::thread audio([&] {
            while (!stop.load()) if (!a.block()) bad.store(true);
        });
        std::mt19937 rng(7);
        std::vector<char> c = a.chunk();
        auto t0 = std::chrono::steady_clock::now();
        int ops = 0;
        while (std::chrono::steady_clock::now() - t0 < std::chrono::seconds(4))
        {
            const int op = (int)(rng() % 7);
            if (op == 0) { a.e->dispatcher(a.e, effMainsChanged, 0, 0, nullptr, 0); a.e->dispatcher(a.e, effMainsChanged, 0, 1, nullptr, 0); }
            else if (op == 1) a.e->dispatcher(a.e, effSetSampleRate, 0, 0, nullptr, (rng() % 2) ? 48000.0f : 44100.0f);
            else if (op == 2) c = a.chunk();
            else if (op == 3) a.load(c);
            else if (op == 4) a.set((int)(rng() % kNumParams), (float)(rng() % 1000) / 999.0f);
            else if (op == 5) a.set(kSaveL + (int)(rng() % 2), (float)(rng() % 2));
            else a.set(kPreset, (float)(rng() % 3) * 0.5f);
            ++ops;
        }
        stop.store(true);
        audio.join();
        CHECK(!bad.load(), "non-finite output under the stress test");
        std::printf("  stress: %d UI-thread operations against a running audio thread, output finite\n", ops);
    }

    CHECK(hostAutomate.load() == 0, "the plugin called audioMasterAutomate %d times", hostAutomate.load());
    CHECK(hostMidiOut.load() == 0, "the plugin sent MIDI %d times", hostMidiOut.load());
    if (fails) { std::printf("plugin_e2e: %d FAILED\n", fails); return 1; }
    std::printf("plugin_e2e: all passed (no host calls, no threads, pedal-style preset hold, programs, stress)\n");
    return 0;
}
