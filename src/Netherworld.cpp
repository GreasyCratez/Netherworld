// Netherworld.cpp - Netherworld: a Dark World-style dual channel reverb pedal for standalone MPCs
// (Dark channel: MOD / SHIM / BLACK; World channel: HALL / PLATE / SPRING; PARA / D>W / W>D routing),
// with its dip switches, ramping, expression and two preset slots.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/nw_engine.h, the parameter order and the pedal's CC map in src/nw_params.h. This file feeds
// the engine, runs ramping / expression (the left-bank dips choose the knobs, the right bank their direction),
// MoTB (momentary footswitches) and the preset toggle.
//
// Threads (the MoodRing 0.1.3 rules): Netherworld never calls the host and never writes its own parameters.
//   * LEDs are drawn by the skin straight from the footswitch / preset parameters.
//   * SAVE L / SAVE R act on any change of their parameter (each touch flips it), so nothing has to reset them.
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its own control is moved (audio thread only).
//   * prepare()/reset() may arrive on the UI thread while process() runs, so they only raise a flag; the engine is
//     prepared / reset at the start of the next block, on the audio thread.
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output, so there is no MIDI code. Knob values are the
// pedal's CC values (docs/CC-MAP.md).

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "nw_engine.h"
#include "nw_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Netherworld starts no threads
#include <vector>

using namespace nwp;

// The ramp: 0..1 position. Ramp-and-hold runs once from 0 to 1 when the pedal turns on, then holds; Bounce goes back
// and forth for as long as a channel is on. "Ramping always gets reset when bypassing" (the manual).
struct Ramper
{
    double t = 0.0;
    void reset() { t = 0.0; }
    float advance(double dt, double rampSec, bool bounce)
    {
        if (bounce)
        {
            t += dt / (2.0 * rampSec);
            t -= std::floor(t);
            return (float)(t < 0.5 ? 2.0 * t : 2.0 - 2.0 * t);
        }
        t = std::min(1.0, t + dt / rampSec);
        return (float)t;
    }
    static double seconds(float rampTime) { return 0.2 * std::pow(150.0, rampTime / 127.0); }   // 0.2 s .. 30 s
    // knob: the knob's value (one end of the travel); SWEEP Top = up to 127, Bottom = down to 0; RISE = clockwise.
    static float apply(float knob, float w, bool rise, bool top)
    {
        const float lo = top ? knob : 0.0f, hi = top ? 127.0f : knob;
        const float a = rise ? lo : hi, b = rise ? hi : lo;
        return a + (b - a) * w;
    }
};

class Netherworld : public mpc::Plugin
{
public:
    Netherworld() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto ch = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        auto sw = [&](const char* id, const char* name, bool def) { addParam(boolParam(id, name, def)); };
        auto plain = [&](Param p) { p.automatable = false; addParam(p); };
        addParam(floatParam("level", "Level", -24.0f, 6.0f, 0.0f, "dB", 1));
        // the pedal face
        knob("decay", "Decay", 64);
        knob("mix", "Mix", 64);
        knob("dwell", "Dwell", 64);
        knob("modify", "Modify", 64);
        knob("tone", "Tone", 80);
        knob("predelay", "Pre-Delay", 16);
        ch("darkprog", "Dark Prog", { "Mod", "Shim", "Black" }, 0);
        ch("routing", "Routing", { "Para", "D>W", "W>D" }, 0);
        ch("worldprog", "World Prog", { "Hall", "Plate", "Spring" }, 0);
        sw("darkon", "Dark On", false);
        sw("worldon", "World On", true);
        ch("preset", "Preset", { "Left", "Live", "Right" }, 1);
        // dip switches, left bank
        sw("dip_mix", "Exp Mix", false);
        sw("dip_dwell", "Exp Dwell", false);
        sw("dip_modify", "Exp Modify", false);
        sw("dip_tone", "Exp Tone", false);
        sw("dip_pd", "Exp PD", false);
        sw("dip_bounce", "Bounce", false);
        sw("dip_motbd", "MoTB D", false);
        sw("dip_motbw", "MoTB W", false);
        // dip switches, right bank
        ch("rise_mix", "Rise Mix", { "Fall", "Rise" }, 0);
        ch("rise_dwell", "Rise Dwell", { "Fall", "Rise" }, 0);
        ch("rise_modify", "Rise Modify", { "Fall", "Rise" }, 0);
        ch("rise_tone", "Rise Tone", { "Fall", "Rise" }, 0);
        ch("rise_pd", "Rise PD", { "Fall", "Rise" }, 0);
        sw("dip_buffer", "Buffer", false);
        sw("dip_trails", "Trails", false);
        ch("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        // extras
        knob("ramptime", "Ramp Time", 64);
        knob("expr", "Expression", 0);
        sw("expactive", "Exp Active", false);
        knob("width", "Width", 127);
        addParam(floatParam("wettrim", "Wet Trim", -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("drytrim", "Dry Trim", -12.0f, 12.0f, 0.0f, "dB", 1));
        sw("darkhold", "Dark Hold", false);
        sw("worldhold", "World Hold", false);
        plain(boolParam("savel", "Save Left", false));
        plain(boolParam("saver", "Save Right", false));
        // BENT page: plugin-only, every one inert while Bend is down
        knob("b_alias", "Alias", 0);
        knob("b_bits", "Bit Drop", 0);
        knob("b_glitch", "Glitch", 0);
        knob("b_starve", "Starve", 0);
        knob("b_cross", "Crosstalk", 0);
        knob("b_howl", "Howl", 0);
        ch("b_chip", "Chip", { "D", "Both", "W" }, 1);
        sw("b_bend", "Bend", false);
        if (numParams() != kNumParams) mpc::log("Netherworld: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0 && newFs != fs_) { fs_ = newFs; engine_.prepare((float)fs_); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        nw::Settings s;
        s.darkProg = effInt(kDarkProg); s.routing = effInt(kRouting); s.worldProg = effInt(kWorldProg);
        // MoTB: the footswitch becomes momentary; holding it flips the channel from the state it was in
        s.darkOn = getBool(kDarkOn) != (effBool(kDipMotbD) && getBool(kDarkHold));
        s.worldOn = getBool(kWorldOn) != (effBool(kDipMotbW) && getBool(kWorldHold));
        s.buffer = effBool(kDipBuffer); s.trails = effBool(kDipTrails);
        s.width = eff(kWidth); s.wetTrimDb = eff(kWetTrim); s.dryTrimDb = eff(kDryTrim); s.levelDb = get(kLevel);
        s.bend = effBool(kBend);
        s.bAlias = eff(kBAlias); s.bBits = eff(kBBits); s.bGlitch = eff(kBGlitch); s.bStarve = eff(kBStarve);
        s.bCross = eff(kBCross); s.bHowl = eff(kBHowl); s.bChip = effInt(kBChip);

        // --- ramping / expression on the knobs whose left-bank dips are on ---
        float decay = eff(kDecay), mix = eff(kMix), dwell = eff(kDwell), modify = eff(kModify), tone = eff(kTone), pd = eff(kPreDelay);
        const bool anyOn = s.darkOn || s.worldOn;
        if (!anyOn) ramper_.reset();                       // bypassed: the ramp starts again when the pedal turns on
        const bool targets[5] = { effBool(kDipMix), effBool(kDipDwell), effBool(kDipModify), effBool(kDipTone), effBool(kDipPD) };
        const bool anyTarget = targets[0] || targets[1] || targets[2] || targets[3] || targets[4];
        const bool expOn = effBool(kExpActive);
        const bool top = effInt(kDipSweep) == 1;
        if (anyTarget)
        {
            float w;
            if (expOn) w = eff(kExpression) / 127.0f;      // heel = where the ramp starts, toe = where it ends
            else w = anyOn ? ramper_.advance(dt, Ramper::seconds(eff(kRampTime)), effBool(kDipBounce)) : 0.0f;
            float* knobs[5] = { &mix, &dwell, &modify, &tone, &pd };
            for (int k = 0; k < 5; ++k)
                if (targets[k]) *knobs[k] = Ramper::apply(*knobs[k], w, effInt(kRiseMix + k) == 1, top);
        }
        else if (expOn)
        {
            // expression plugged in, no dips: it drives DECAY as if Rise and Bottom were set (manual)
            decay = Ramper::apply(decay, eff(kExpression) / 127.0f, true, false);
        }
        s.decay = decay; s.mix = mix; s.dwell = dwell; s.modify = modify; s.tone = tone; s.preDelay = pd;
        s.shimFreeze = false;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[32];
        const int iv = (int)std::lround(v);
        auto secs = [&](double sec) {
            std::snprintf(buf, sizeof buf, sec < 1.0 ? "%.0f ms" : (sec < 10.0 ? "%.2f s" : "%.1f s"), sec < 1.0 ? sec * 1000.0 : sec);
            out = buf;
        };
        switch (index)
        {
            case kDecay:
            {
                const int prog = getInt(kDarkProg);
                const float d = v / 127.0f;
                if (prog == nw::kMod) { secs(0.25 * std::pow(48.0, d)); return true; }
                if (iv >= 127) { out = prog == nw::kShim ? "Freeze" : "Locked"; return true; }
                if (prog == nw::kShim) { secs(0.03 * std::pow(200.0, d)); return true; }
                std::snprintf(buf, sizeof buf, "%.1f dB", -50.0 + 47.0 * std::min(1.0, v / 126.0));
                out = buf; return true;
            }
            case kDwell:
                if (getInt(kWorldProg) == nw::kHall) { secs(0.35 * std::pow(40.0, v / 127.0)); return true; }
                break;
            case kModify:
            {
                const int prog = getInt(kDarkProg);
                const float m = v / 127.0f;
                if (prog == nw::kShim)
                {
                    const float up = nw::clampf((m - 0.55f) / 0.45f, 0.0f, 1.0f), dn = nw::clampf((0.45f - m) / 0.45f, 0.0f, 1.0f);
                    if (up > 0.0f) std::snprintf(buf, sizeof buf, "+1 oct %d%%", (int)std::lround(up * 100.0f));
                    else if (dn > 0.0f) std::snprintf(buf, sizeof buf, "-1 oct %d%%", (int)std::lround(dn * 100.0f));
                    else std::snprintf(buf, sizeof buf, "No oct");
                    out = buf; return true;
                }
                if (prog == nw::kBlack)
                {
                    if (iv <= 0) { out = "Silent"; return true; }
                    std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10(2.2 * std::pow((double)m, 1.6)));
                    out = buf; return true;
                }
                break;
            }
            case kPreDelay:
                std::snprintf(buf, sizeof buf, "%.0f ms", (double)v / 127.0 * 200.0);
                out = buf; return true;
            case kRampTime: secs(Ramper::seconds(v)); return true;
            case kWidth:
                if (iv <= 0) { out = "Mono"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 1.27f));
                out = buf; return true;
            case kSaveL: case kSaveR: case kDarkHold: case kWorldHold: out = ""; return true;
            case kBAlias:
            {
                if (iv <= 0) { out = "Stock"; return true; }
                std::snprintf(buf, sizeof buf, "/%.1f", 1.0 + 15.0 * (double)v / 127.0);
                out = buf; return true;
            }
            case kBBits:
                if (iv <= 0) { out = "Stock"; return true; }
                std::snprintf(buf, sizeof buf, "%.1f bit", 16.0 - 12.0 * (double)v / 127.0);
                out = buf; return true;
            case kBGlitch: case kBStarve: case kBCross: case kBHowl:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 1.27f));
                out = buf; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float && param(index).max >= 127.0f)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "NWS1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // a state from an older version holds fewer parameters: the rest keep their current values
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        for (;;)   // take the staging buffer: wait (UI thread, microseconds) while the audio thread reads a previous one
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x3153574E;   // "NWS1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Netherworld";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('N', 't', 'h', 'W');   // == "uid" in plugin.json
        i.version = 2000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;     // trails and frozen sounds ring on
        return i;
    }

    // What a preset slot stores: what the pedal saves (knobs, toggles, dips) plus ramp time, width and the bends.
    // Not the footswitches, the preset toggle itself, momentary buttons, expression, level or the internal trimmers.
    static bool inPreset(int i)
    {
        return i != kLevel && i != kDarkOn && i != kWorldOn && i != kPreset && i != kExpression && i != kExpActive &&
               i != kWetTrim && i != kDryTrim && i != kDarkHold && i != kWorldHold && i != kSaveL && i != kSaveR;
    }

    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: L or R plays that slot's values without moving any
    // control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const int slot = pr == 0 ? 0 : 1;
            const bool recall = pr != 1 && slots_[slot].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[slot].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        ramper_.reset();
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs (original settings; pedal values) --------------------------------------------------------
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});
        prog("Velvet Hall", { { kDwell, 92 }, { kMix, 58 }, { kTone, 70 }, { kPreDelay, 30 } });
        prog("Tin Plate", { { kWorldProg, 1 }, { kDwell, 70 }, { kTone, 100 }, { kMix, 54 }, { kPreDelay, 8 } });
        prog("Surf Tank", { { kWorldProg, 2 }, { kDwell, 82 }, { kTone, 96 }, { kMix, 62 }, { kPreDelay, 0 } });
        prog("Worn Tape Room", { { kDarkOn, 1 }, { kWorldOn, 0 }, { kDecay, 70 }, { kModify, 88 }, { kTone, 62 }, { kMix, 66 } });
        prog("Glitch Halo", { { kDarkOn, 1 }, { kDarkProg, 1 }, { kDecay, 20 }, { kModify, 112 }, { kRouting, 1 }, { kDwell, 70 }, { kMix, 62 } });
        prog("Undertow", { { kDarkOn, 1 }, { kDarkProg, 1 }, { kDecay, 100 }, { kModify, 14 }, { kWorldProg, 1 }, { kDwell, 60 }, { kMix, 72 }, { kTone, 66 } });
        prog("Black Ice", { { kDarkOn, 1 }, { kWorldOn, 0 }, { kDarkProg, 2 }, { kDecay, 64 }, { kModify, 84 }, { kMix, 70 }, { kTone, 88 } });
        prog("Frozen Nave", { { kDarkOn, 1 }, { kDarkProg, 2 }, { kDecay, 58 }, { kModify, 80 }, { kRouting, 1 }, { kDwell, 108 }, { kMix, 76 }, { kLevel, -6 } });
        prog("Tape Into Hall", { { kDarkOn, 1 }, { kDecay, 48 }, { kModify, 64 }, { kRouting, 1 }, { kDwell, 86 }, { kMix, 66 } });
        prog("Hall Into Tape", { { kDarkOn, 1 }, { kDecay, 40 }, { kModify, 100 }, { kRouting, 2 }, { kDwell, 74 }, { kMix, 64 }, { kTone, 70 } });
        prog("Breathing Room", { { kDwell, 96 }, { kMix, 70 }, { kDipDwell, 1 }, { kDipMix, 1 }, { kDipBounce, 1 }, { kRampTime, 84 } });
        prog("Slow Bloom", { { kDwell, 100 }, { kMix, 92 }, { kDipMix, 1 }, { kRiseMix, 1 }, { kRampTime, 100 }, { kPreDelay, 40 } });
        prog("Spring Into Black", { { kDarkOn, 1 }, { kDarkProg, 2 }, { kWorldProg, 2 }, { kRouting, 2 }, { kDecay, 70 }, { kModify, 76 }, { kDwell, 76 }, { kMix, 70 }, { kLevel, -3 } });
        prog("Bent: Dying Battery", { { kDarkOn, 1 }, { kDecay, 70 }, { kModify, 70 }, { kMix, 66 }, { kBend, 1 }, { kBStarve, 92 }, { kBBits, 40 } });
        prog("Bent: Chip Glitch", { { kDarkOn, 1 }, { kDarkProg, 1 }, { kDecay, 40 }, { kModify, 100 }, { kMix, 64 }, { kBend, 1 }, { kBGlitch, 84 }, { kBAlias, 50 } });
        prog("Bent: Howler", { { kWorldProg, 1 }, { kDwell, 90 }, { kMix, 66 }, { kBend, 1 }, { kBHowl, 70 }, { kBCross, 40 }, { kDarkOn, 1 } });
    }

    nw::Engine engine_;
    Ramper ramper_;
    double fs_ = 48000.0;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Netherworld)
