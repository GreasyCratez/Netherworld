// dsp_test.cpp - Netherworld engine checks (no SDK needed): built and run by tools/run_tests.py.
//
// SPDX-License-Identifier: MIT

#include "nw_engine.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <vector>

using nw::Engine;
using nw::Settings;

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); ++fails; } \
                              else { std::printf("ok:   "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float kFs = 48000.0f;
static const int kBlock = 128;

struct Render
{
    std::vector<float> l, r;
};

// in(i) -> input sample; settings may change through fn(block index, settings)
template <typename In, typename Fn>
static Render render(Engine& e, Settings s, int frames, In in, Fn fn)
{
    Render out;
    out.l.resize((size_t)frames); out.r.resize((size_t)frames);
    std::vector<float> il(kBlock), ir(kBlock);
    for (int pos = 0, b = 0; pos < frames; pos += kBlock, ++b)
    {
        const int n = std::min(kBlock, frames - pos);
        fn(b, s);
        e.set(s);
        for (int i = 0; i < n; ++i) { il[(size_t)i] = in(pos + i, 0); ir[(size_t)i] = in(pos + i, 1); }
        e.process(il.data(), ir.data(), out.l.data() + pos, out.r.data() + pos, n);
    }
    return out;
}
static void noop(int, Settings&) {}

static float rms(const std::vector<float>& v, int a, int b)
{
    double s = 0.0;
    for (int i = a; i < b; ++i) s += (double)v[(size_t)i] * v[(size_t)i];
    return (float)std::sqrt(s / std::max(1, b - a));
}
static float peak(const Render& r)
{
    float p = 0.0f;
    for (size_t i = 0; i < r.l.size(); ++i) p = std::max(p, std::max(std::fabs(r.l[i]), std::fabs(r.r[i])));
    return p;
}
static bool finite(const Render& r)
{
    for (size_t i = 0; i < r.l.size(); ++i) if (!std::isfinite(r.l[i]) || !std::isfinite(r.r[i])) return false;
    return true;
}
static float noiseAt(int i, int ch)
{
    uint32_t x = (uint32_t)(i * 2 + ch) * 2654435761u + 12345u;
    x ^= x >> 13; x *= 0x5bd1e995u; x ^= x >> 15;
    return ((float)(x & 0xffff) / 32768.0f - 1.0f) * 0.25f;
}
static float burst(int i, int ch) { return i < (int)(0.3f * kFs) ? noiseAt(i, ch) * 2.0f : 0.0f; }   // 300 ms of loud noise

static std::unique_ptr<Engine> fresh() { auto e = std::make_unique<Engine>(); e->prepare(kFs); return e; }

int main()
{
    // 1. every program x routing, both channels on, extreme knobs, random knob moves: finite and bounded
    {
        bool allOk = true;
        float worst = 0.0f;
        for (int dp = 0; dp < 3; ++dp)
            for (int wp = 0; wp < 3; ++wp)
                for (int rt = 0; rt < 3; ++rt)
                {
                    auto e = fresh();
                    Settings s; s.darkOn = s.worldOn = true; s.darkProg = dp; s.worldProg = wp; s.routing = rt;
                    s.mix = 110; s.decay = 120; s.dwell = 127; s.modify = 127; s.tone = 127;
                    uint32_t seed = (uint32_t)(dp * 9 + wp * 3 + rt + 1);
                    Render r = render(*e, s, (int)(4.0f * kFs), noiseAt, [&](int b, Settings& st) {
                        if (b % 40 == 39)
                        {
                            seed = seed * 1664525u + 1013904223u;
                            st.decay = (float)(seed >> 25); st.modify = (float)((seed >> 18) & 127);
                            st.dwell = (float)((seed >> 11) & 127); st.preDelay = (float)((seed >> 4) & 127);
                        }
                    });
                    const float p = peak(r);
                    worst = std::max(worst, p);
                    if (!finite(r) || p > 8.0f) { allOk = false; std::printf("  dark %d world %d routing %d: peak %.2f\n", dp, wp, rt, (double)p); }
                }
        CHECK(allOk, "27 program/routing combinations stay finite and bounded (worst peak %.2f)", (double)worst);
    }

    // 2. BENT off is bit-identical whatever the bend knobs say
    {
        auto a = fresh(), b = fresh();
        Settings s; s.darkOn = true; s.darkProg = nw::kShim; s.routing = nw::kDtoW;
        Settings t = s; t.bAlias = 90; t.bBits = 80; t.bGlitch = 100; t.bStarve = 70; t.bCross = 60; t.bHowl = 50; t.bChip = 0;
        Render ra = render(*a, s, (int)(2.0f * kFs), noiseAt, noop);
        Render rb = render(*b, t, (int)(2.0f * kFs), noiseAt, noop);
        bool same = true;
        for (size_t i = 0; i < ra.l.size(); ++i) if (ra.l[i] != rb.l[i] || ra.r[i] != rb.r[i]) { same = false; break; }
        CHECK(same, "Bend down: output bit-identical with every bend knob up");
        auto c = fresh();
        t.bend = true;
        Render rc = render(*c, t, (int)(2.0f * kFs), noiseAt, noop);
        bool diff = false;
        for (size_t i = 0; i < ra.l.size(); ++i) if (ra.l[i] != rc.l[i]) { diff = true; break; }
        CHECK(diff && finite(rc) && peak(rc) < 8.0f, "Bend up changes the sound and stays bounded (peak %.2f)", (double)peak(rc));
    }

    // 3. both channels off, no trails: the dry path is untouched (unity, stereo)
    {
        auto e = fresh();
        Settings s; s.darkOn = false; s.worldOn = false; s.mix = 127;
        Render r = render(*e, s, (int)(0.5f * kFs), noiseAt, noop);
        float err = 0.0f;
        for (int i = 0; i < (int)r.l.size(); ++i) err = std::max(err, std::max(std::fabs(r.l[(size_t)i] - noiseAt(i, 0)), std::fabs(r.r[(size_t)i] - noiseAt(i, 1))));
        CHECK(err < 1e-6f, "bypassed: output equals input (max error %.2g)", (double)err);
    }

    // 4. MIX full CCW: dry only; full CW: no dry
    {
        auto e = fresh();
        Settings s; s.worldOn = true; s.mix = 0;
        Render r = render(*e, s, (int)(0.5f * kFs), noiseAt, noop);
        float err = 0.0f;
        for (int i = 0; i < (int)r.l.size(); ++i) err = std::max(err, std::fabs(r.l[(size_t)i] - noiseAt(i, 0)));
        CHECK(err < 1e-6f, "MIX 0: dry only (max error %.2g)", (double)err);
        auto f = fresh();
        s.mix = 127; s.preDelay = 127;   // 200 ms pre-delay: the first 150 ms of output must be silent if no dry
        Render q = render(*f, s, (int)(0.5f * kFs), noiseAt, noop);
        CHECK(rms(q.l, 0, (int)(0.15f * kFs)) < 1e-4f, "MIX 127: no dry (rms before the pre-delay %.2g)", (double)rms(q.l, 0, (int)(0.15f * kFs)));
    }

    // 5. pre-delay: a click comes back no earlier than PRE-DELAY (Hall, 100 ms)
    for (int prog = 0; prog < 3; ++prog)
    {
        auto e = fresh();
        Settings s; s.worldOn = true; s.worldProg = prog; s.mix = 127; s.preDelay = 63.5f;
        Render r = render(*e, s, (int)(0.4f * kFs), [](int i, int) { return i == 0 ? 1.0f : 0.0f; }, noop);
        int first = -1;
        for (int i = 0; i < (int)r.l.size(); ++i) if (std::fabs(r.l[(size_t)i]) > 1e-4f || std::fabs(r.r[(size_t)i]) > 1e-4f) { first = i; break; }
        const float ms = first * 1000.0f / kFs;
        CHECK(first >= 0 && ms >= 99.0f && ms < 140.0f, "pre-delay 100 ms (world prog %d): first reflection at %.1f ms", prog, (double)ms);
    }

    // 6. DWELL: a longer tail at higher DWELL (every World program)
    for (int prog = 0; prog < 3; ++prog)
    {
        float tail[2];
        for (int k = 0; k < 2; ++k)
        {
            auto e = fresh();
            Settings s; s.worldOn = true; s.worldProg = prog; s.mix = 127; s.preDelay = 0; s.dwell = k ? 115.0f : 25.0f;
            Render r = render(*e, s, (int)(2.5f * kFs), burst, noop);
            tail[k] = rms(r.l, (int)(1.3f * kFs), (int)(1.6f * kFs));
        }
        CHECK(tail[1] > tail[0] * 4.0f, "DWELL lengthens the tail (world prog %d: %.2g -> %.2g)", prog, (double)tail[0], (double)tail[1]);
    }

    // 7. MOD: DECAY lengthens the tail; MODIFY makes the tape noisy (hiss with no input)
    {
        float tail[2];
        for (int k = 0; k < 2; ++k)
        {
            auto e = fresh();
            Settings s; s.darkOn = true; s.worldOn = false; s.mix = 127; s.modify = 0; s.decay = k ? 110.0f : 20.0f;
            Render r = render(*e, s, (int)(2.5f * kFs), burst, noop);
            tail[k] = rms(r.l, (int)(1.3f * kFs), (int)(1.6f * kFs));
        }
        CHECK(tail[1] > tail[0] * 4.0f, "MOD: DECAY lengthens the tail (%.2g -> %.2g)", (double)tail[0], (double)tail[1]);
        auto e = fresh();
        Settings s; s.darkOn = true; s.worldOn = false; s.mix = 127; s.modify = 127;
        Render r = render(*e, s, (int)(1.0f * kFs), [](int, int) { return 0.0f; }, noop);
        const float h = rms(r.l, (int)(0.2f * kFs), (int)(1.0f * kFs));
        CHECK(h > 1e-3f && h < 0.05f, "MOD: MODIFY full = audible tape hiss in silence (rms %.2g)", (double)h);
    }

    // 8. BLACK: a loud burst is frozen and sustains; DECAY full lets nothing in
    {
        auto e = fresh();
        Settings s; s.darkOn = true; s.worldOn = false; s.darkProg = nw::kBlack; s.mix = 127; s.decay = 50; s.modify = 90;
        Render r = render(*e, s, (int)(6.0f * kFs), burst, noop);
        const float a = rms(r.l, (int)(1.5f * kFs), (int)(2.5f * kFs)), b = rms(r.l, (int)(5.0f * kFs), (int)(6.0f * kFs));
        CHECK(a > 0.01f && b > a * 0.7f && b < a * 1.4f, "BLACK freezes the burst and holds it (rms %.3g at 2 s, %.3g at 5.5 s)", (double)a, (double)b);
        auto f = fresh();
        s.decay = 127;
        Render q = render(*f, s, (int)(2.0f * kFs), burst, noop);
        CHECK(peak(q) < 1e-4f, "BLACK with DECAY full: nothing gets in (peak %.2g)", (double)peak(q));
        // a second, louder note replaces the first (output keeps sounding, no blow-up)
        auto g = fresh();
        s.decay = 40;
        Render z = render(*g, s, (int)(5.0f * kFs), [](int i, int ch) {
            const int t2 = (int)(2.5f * kFs);
            return burst(i, ch) + (i >= t2 && i < t2 + (int)(0.2f * kFs) ? std::sin(0.05f * (float)i) * 0.6f : 0.0f);
        }, noop);
        const float c = rms(z.l, (int)(4.0f * kFs), (int)(5.0f * kFs));
        CHECK(finite(z) && c > 0.01f && peak(z) < 4.0f, "BLACK: a new loud note re-captures (rms %.3g after, peak %.2f)", (double)c, (double)peak(z));
    }

    // 9. SHIM: DECAY full freezes the loop (sound continues after the input stops)
    {
        auto e = fresh();
        Settings s; s.darkOn = true; s.worldOn = false; s.darkProg = nw::kShim; s.mix = 127; s.decay = 60; s.modify = 64;
        Render r = render(*e, s, (int)(8.0f * kFs), [](int i, int ch) { return i < (int)(3.0f * kFs) ? noiseAt(i, ch) : 0.0f; },
                          [](int b, Settings& st) { if (b * kBlock >= (int)(2.9f * kFs)) st.decay = 127; });
        const float late = rms(r.l, (int)(7.0f * kFs), (int)(8.0f * kFs));
        CHECK(late > 0.01f && finite(r), "SHIM freeze keeps looping 4 s after the input stops (rms %.3g)", (double)late);
        auto f = fresh();
        s.decay = 10;   // crazy fast swaps, octave up
        s.modify = 127;
        Render q = render(*f, s, (int)(3.0f * kFs), noiseAt, noop);
        CHECK(finite(q) && peak(q) < 8.0f && rms(q.l, kFs, 3 * kFs) > 0.01f, "SHIM fast + octave up: sound, bounded (peak %.2f)", (double)peak(q));
    }

    // 10. TRAILS: switching the World channel off keeps its tail with TRAILS, cuts it without
    {
        float tail[2];
        for (int k = 0; k < 2; ++k)
        {
            auto e = fresh();
            Settings s; s.worldOn = true; s.mix = 127; s.dwell = 110; s.trails = k == 1; s.preDelay = 0;
            Render r = render(*e, s, (int)(2.0f * kFs), burst, [](int b, Settings& st) { if (b * kBlock >= (int)(0.5f * kFs)) st.worldOn = false; });
            tail[k] = rms(r.l, (int)(0.8f * kFs), (int)(1.2f * kFs));
        }
        CHECK(tail[0] < 1e-4f && tail[1] > 0.01f, "TRAILS: tail after bypass %.2g without, %.2g with", (double)tail[0], (double)tail[1]);
    }

    // 11. series routing: D>W sends the Dark sound into World (World alone on the same input differs)
    {
        auto a = fresh(), b = fresh();
        Settings s; s.darkOn = s.worldOn = true; s.darkProg = nw::kMod; s.mix = 127; s.routing = nw::kDtoW;
        Render ra = render(*a, s, (int)(1.0f * kFs), noiseAt, noop);
        s.routing = nw::kPara;
        Render rb = render(*b, s, (int)(1.0f * kFs), noiseAt, noop);
        double d = 0.0;
        for (size_t i = 0; i < ra.l.size(); ++i) d += std::fabs(ra.l[i] - rb.l[i]);
        CHECK(d > 1.0 && finite(ra), "D>W differs from PARA (sum |diff| %.1f)", d);
    }

    // 12. levels: steady noise in, each program's wet RMS in a sane window (no channel far louder than the others)
    {
        const char* names[6] = { "MOD", "SHIM", "BLACK", "HALL", "PLATE", "SPRING" };
        bool ok = true;
        for (int k = 0; k < 6; ++k)
        {
            auto e = fresh();
            Settings s; s.mix = 127; s.preDelay = 0;
            if (k < 3) { s.darkOn = true; s.worldOn = false; s.darkProg = k; s.decay = 64; s.modify = k == 2 ? 90.0f : 64.0f; }
            else { s.worldOn = true; s.worldProg = k - 3; s.dwell = 64; }
            Render r = render(*e, s, (int)(3.0f * kFs), noiseAt, noop);
            const float in = 0.25f / std::sqrt(3.0f);
            const float db = 20.0f * std::log10(rms(r.l, kFs, 3 * kFs) / in + 1e-9f);
            std::printf("  %-6s wet level %+.1f dB re input\n", names[k], (double)db);
            if (db < -18.0f || db > 9.0f) ok = false;
        }
        CHECK(ok, "every program's wet level within -18 .. +9 dB of the input");
    }

    // 13. CPU: 10 s at 48 kHz, worst combination (both channels, series), realtime factor
    {
        const int dp[3] = { nw::kMod, nw::kShim, nw::kBlack };
        for (int k = 0; k < 3; ++k)
        {
            auto e = fresh();
            Settings s; s.darkOn = s.worldOn = true; s.darkProg = dp[k]; s.worldProg = nw::kSpring; s.routing = nw::kDtoW; s.modify = 100;
            const auto t0 = std::chrono::steady_clock::now();
            Render r = render(*e, s, (int)(10.0f * kFs), noiseAt, noop);
            const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::printf("  CPU dark %d + spring, D>W: %.2f %% of one core (x86)\n", dp[k], sec / 10.0 * 100.0);
            (void)r;
        }
        auto e = fresh();
        Settings s; s.darkOn = s.worldOn = true; s.darkProg = nw::kMod; s.worldProg = nw::kPlate; s.bend = true;
        s.bGlitch = 80; s.bStarve = 60; s.bAlias = 40; s.bBits = 40; s.bCross = 40; s.bHowl = 40;
        const auto t0 = std::chrono::steady_clock::now();
        Render r = render(*e, s, (int)(10.0f * kFs), noiseAt, noop);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("  CPU mod + plate + every bend: %.2f %% of one core (x86)\n", sec / 10.0 * 100.0);
        CHECK(finite(r), "bent render finite");
    }

    // 14. SHIM regeneration never runs away (0.1.1 bug: -1 oct, ~500 ms slices, a sustained sound grew louder and
    //     louder on the left, from DC piling up in the feedback). Steady input: level flat and centred for 90 s;
    //     a burst then silence: the tail dies.
    {
        const float mods[3] = { 0.0f, 64.0f, 127.0f }, decs[3] = { 50.0f, 68.0f, 95.0f };
        bool flat = true, dies = true;
        float worstGrow = -99.0f, worstLR = 0.0f, worstTail = -200.0f;
        for (float m : mods)
            for (float d : decs)
            {
                Settings s; s.darkOn = true; s.worldOn = false; s.darkProg = nw::kShim; s.decay = d; s.modify = m; s.mix = 100;
                auto e = fresh();
                Render r = render(*e, s, (int)(90.0f * kFs), noiseAt, noop);
                const int a = (int)(10.0f * kFs), b = (int)(20.0f * kFs), c = (int)(80.0f * kFs), z = (int)(90.0f * kFs);
                auto db = [](float v) { return 20.0f * std::log10(v + 1e-9f); };
                const float grow = std::max(db(rms(r.l, c, z)) - db(rms(r.l, a, b)), db(rms(r.r, c, z)) - db(rms(r.r, a, b)));
                const float lr = std::fabs(db(rms(r.l, c, z)) - db(rms(r.r, c, z)));
                worstGrow = std::max(worstGrow, grow); worstLR = std::max(worstLR, lr);
                if (grow > 1.5f || lr > 3.0f) { flat = false; std::printf("  steady d %.0f m %.0f: +%.1f dB, L-R %.1f dB\n", (double)d, (double)m, (double)grow, (double)lr); }
                auto f = fresh();
                Render t = render(*f, s, (int)(40.0f * kFs), burst, noop);
                const float tail = db(std::max(rms(t.l, (int)(30.0f * kFs), (int)(40.0f * kFs)), rms(t.r, (int)(30.0f * kFs), (int)(40.0f * kFs))));
                worstTail = std::max(worstTail, tail);
                if (tail > -80.0f) { dies = false; std::printf("  burst d %.0f m %.0f: tail %.1f dB at 30-40 s\n", (double)d, (double)m, (double)tail); }
            }
        CHECK(flat, "SHIM steady input 90 s: level flat and centred (worst growth %+.1f dB, worst L-R %.1f dB)", (double)worstGrow, (double)worstLR);
        CHECK(dies, "SHIM burst then silence: the tail dies (worst %.0f dB at 30-40 s)", (double)worstTail);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
