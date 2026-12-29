// nw_engine.h - Netherworld's DSP: two reverb channels ("Dark" and "World"), routing, mix, trails and the BENT bends.
// No SDK dependency (the tests build it on its own).
//
// SPDX-License-Identifier: MIT
//
// Signal flow (one stereo block, every 32 samples a control step):
//
//   in L/R ──┬──────────────────────────────────────── dry (the pedal's analog dry path: stereo, untouched) ──┐
//            └─ mono sum ─┬─ DARK  (MOD | SHIM | BLACK) ── resonant low-pass (TONE) ─┐                       │
//                         └─ WORLD (pre-delay ─ HALL | PLATE | SPRING) ── low-pass ───┤ routing:              │
//                                                       PARA: D + W   D>W: D + W(D)   W>D: W + D(W)           │
//                                                          wet ── width ── wet trim ── MIX ───────────────── + ─ level ─ out
//
// DARK channel (the "impossible" one):
//   MOD    a heavily modulated FDN reverb, then a worn video tape: wow, flutter, bandwidth loss, sample-and-hold,
//          bit crush, hiss, pops and drop-outs. DECAY = reverb time and amount, MODIFY = how broken the tape is.
//   SHIM   two looping paths: one records a slice of the input (plus the reverb, so it never quite dies) while the
//          other loops the slice it recorded last; they swap every DECAY period (fast = glitchy stutter, slow = drones,
//          full = freeze). MODIFY mixes in the slice an octave up (clockwise) or down (counter-clockwise), read at
//          2x / 0.5x speed. Everything is washed through a long FDN reverb.
//   BLACK  a loud note (above the DECAY threshold) clears the frozen sound and captures the new one into a lossless
//          FDN tank (feedback exactly 1, no damping, no modulation): it rings forever. Two tanks crossfade so a new
//          capture never clicks. MODIFY = volume of the frozen sound. DECAY full = nothing new gets in.
// WORLD channel (the "natural" one): DWELL = size, decay time and intensity together, PRE-DELAY 0..200 ms.
//   HALL   8-line FDN with input diffusion and slow modulation, size and decay from DWELL.
//   PLATE  the plate tank published by Jon Dattorro ("Effect Design Part 1", JAES 1997), stereo taps from his table.
//   SPRING two springs (L/R): a loop delay with a chain of 20 stretched first-order allpasses (dispersion: the chirp),
//          loop low-pass and a soft clip (the spring overloads), slightly darker TONE than Hall and Plate.
//
// Realtime: every buffer is allocated once in the constructor, sized for 96 kHz (above that, lengths are clamped).
// No allocation, locks or I/O in process(); transcendental functions only at control rate.

#pragma once

#include "gc_memory.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace nw {

constexpr float kPi = 3.14159265358979f;
constexpr double kMaxFs = 96000.0;
constexpr int kCtl = 32;                      // control step (samples)

enum { kMod, kShim, kBlack };                 // Dark programs
enum { kHall, kPlate, kSpring };              // World programs
enum { kPara, kDtoW, kWtoD };                 // routing

inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
inline float softClip(float x)                // cubic, saturates at +-1 for |x| >= 1.5
{
    if (x > 1.5f) return 1.0f;
    if (x < -1.5f) return -1.0f;
    return x - (4.0f / 27.0f) * x * x * x;
}
inline float lpCoef(float hz, float fs) { return 1.0f - std::exp(-2.0f * kPi * hz / fs); }

struct Rng
{
    uint32_t s;
    explicit Rng(uint32_t seed = 1) : s(seed ? seed : 1u) {}
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }
    float bi() { return uni() * 2.0f - 1.0f; }
};

// Sine oscillator by rotation (no sin() per sample); renormalised every control step.
struct Osc
{
    float s = 0.0f, c = 1.0f, ws = 0.0f, wc = 1.0f;
    void setHz(float hz, float fs) { const float w = 2.0f * kPi * hz / fs; ws = std::sin(w); wc = std::cos(w); }
    void phase(float p) { s = std::sin(p); c = std::cos(p); }
    float step() { const float ns = s * wc + c * ws, nc = c * wc - s * ws; s = ns; c = nc; return s; }
    void renorm() { const float g = 1.5f - 0.5f * (s * s + c * c); s *= g; c *= g; }
};

struct LP1
{
    float z = 0.0f, a = 1.0f;
    float run(float x) { z += a * (x - z); return z; }
};

// Topology-preserving state-variable filter (Simper). Coefficients at control rate.
struct Svf
{
    float a1 = 1.0f, a2 = 0.0f, a3 = 0.0f, k = 1.4f, ic1 = 0.0f, ic2 = 0.0f, v1 = 0.0f;
    void set(float fc, float q, float fs)
    {
        const float g = std::tan(kPi * clampf(fc, 10.0f, 0.45f * fs) / fs);
        k = 1.0f / q;
        a1 = 1.0f / (1.0f + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    float lp(float v0)
    {
        const float v3 = v0 - ic2;
        v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        return v2;
    }
    float bp(float v0) { lp(v0); return v1; }
    void clear() { ic1 = ic2 = v1 = 0.0f; }
};

// Power-of-two ring. tap(d) = the sample pushed d steps ago (d >= 1) when read before this step's push.
struct Line
{
    gc::Twin<float> b;      // two copies: a preset pick swaps them, it wipes nothing
    int mask = 0, w = 0;
    void alloc(int minSize) { int n = 16; while (n < minSize) n <<= 1; b.assign((size_t)n, 0.0f); mask = n - 1; w = 0; }
    void clear() { b.clear(); w = 0; }
    void tend(int n) { b.tend(n); }      // once a block, before any write; the owners below pass it on to the lines they clear()
    int size() const { return mask + 1; }
    void push(float x) { b[(size_t)w] = x; w = (w + 1) & mask; }
    float tap(int d) const { return b[(size_t)((w - d) & mask)]; }
    float tapf(float d) const
    {
        const int i = (int)d;
        const float f = d - (float)i;
        const float a = tap(i);
        return a + (tap(i + 1) - a) * f;
    }
};

// Schroeder allpass on a Line (fractional delay allowed).
struct Ap
{
    Line ln;
    float d = 1.0f, g = 0.5f;
    void alloc(int n) { ln.alloc(n + 4); }
    void set(float delay, float gain) { d = clampf(delay, 1.0f, (float)ln.size() - 3.0f); g = gain; }
    float run(float x) { const float z = ln.tapf(d); const float v = x + g * z; ln.push(v); return z - g * v; }
    float runAt(float x, float delay) { const float z = ln.tapf(delay); const float v = x + g * z; ln.push(v); return z - g * v; }
    void clear() { ln.clear(); }
    void tend(int n) { ln.tend(n); }
};

inline void hadamard8(float* v)
{
    for (int h = 1; h < 8; h <<= 1)
        for (int i = 0; i < 8; i += h * 2)
            for (int j = i; j < i + h; ++j) { const float a = v[j], b = v[j + h]; v[j] = a + b; v[j + h] = a - b; }
    for (int i = 0; i < 8; ++i) v[i] *= 0.35355339f;
}

// 8-line feedback delay network (orthogonal Hadamard feedback: lossless when every gain is 1 and damping is off).
struct Fdn8
{
    Line ln[8];
    float baseMs[8] = {};
    float cur[8] = {}, inc[8] = {}, g[8] = {};
    float dz[8] = {};
    float da = 1.0f;
    bool damp = false;
    bool modOn[8] = {};
    Osc lfo[8];
    float modDepth = 0.0f;
    int maxLen = 0;
    float fs = 48000.0f;

    void alloc(int maxSamples) { maxLen = maxSamples; for (auto& l : ln) l.alloc(maxSamples + 8); }
    void setup(const float* ms, const bool* mod, const float* rates, float sampleRate)
    {
        fs = sampleRate;
        for (int i = 0; i < 8; ++i)
        {
            baseMs[i] = ms[i]; modOn[i] = mod[i];
            lfo[i].setHz(rates[i], fs); lfo[i].phase(1.1f * (float)i);
            cur[i] = clampf(ms[i] * 0.001f * fs, 4.0f, (float)maxLen - 4.0f); inc[i] = 0.0f; g[i] = 0.0f;
        }
    }
    void clear() { for (auto& l : ln) l.clear(); for (float& z : dz) z = 0.0f; }
    void tend(int n) { for (auto& l : ln) l.tend(n); }
    // size: length scale; rt60 <= 0: infinite (gain 1); dampHz <= 0: no damping; fb: extra feedback factor
    // (0 drains the network). integer: lengths rounded (needed for a truly lossless freeze).
    void control(float size, float rt60, float dampHz, float modSamples, float fb, int n, bool integer = false)
    {
        modDepth = modSamples;
        const float lim = (float)maxLen - 2.0f * modSamples - 4.0f;
        for (int i = 0; i < 8; ++i)
        {
            float t = clampf(baseMs[i] * 0.001f * fs * size, 4.0f, lim);
            if (integer) { t = std::floor(t); cur[i] = t; inc[i] = 0.0f; }
            else inc[i] = (t - cur[i]) / (float)n;
            g[i] = (rt60 > 0.0f ? std::pow(10.0f, -3.0f * t / (rt60 * fs)) : 1.0f) * fb;
            if (modOn[i]) lfo[i].renorm();
        }
        damp = dampHz > 0.0f;
        da = damp ? lpCoef(dampHz, fs) : 1.0f;
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        float v[8];
        for (int i = 0; i < 8; ++i)
        {
            cur[i] += inc[i];
            const float d = modOn[i] && modDepth > 0.0f ? cur[i] + modDepth * (1.0f + lfo[i].step()) : cur[i];
            v[i] = ln[i].tapf(d);
        }
        oL = (v[0] - v[2] + v[4] - v[6] + 0.5f * (v[1] + v[7])) * 0.42f;
        oR = (v[1] - v[3] + v[5] - v[7] + 0.5f * (v[0] + v[6])) * 0.42f;
        for (int i = 0; i < 8; ++i)
        {
            if (damp) { dz[i] += da * (v[i] - dz[i]); v[i] = dz[i]; }
            v[i] *= g[i];
        }
        hadamard8(v);
        v[0] += inL; v[2] -= inL; v[4] += inL; v[6] -= inL;
        v[1] += inR; v[3] += inR; v[5] -= inR; v[7] -= inR;
        for (int i = 0; i < 8; ++i) ln[i].push(v[i]);
    }
};

// ==================================================================================================================
// WORLD algorithms
// ==================================================================================================================
struct Hall
{
    Ap difL[4], difR[4];
    Fdn8 fdn;
    float fs = 48000.0f;

    void alloc()
    {
        for (auto& a : difL) a.alloc((int)(0.016 * kMaxFs));
        for (auto& a : difR) a.alloc((int)(0.016 * kMaxFs));
        fdn.alloc((int)(0.0805 * 1.3 * kMaxFs) + 64);
    }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        static const float ms[8] = { 31.3f, 37.9f, 43.1f, 47.3f, 53.9f, 61.7f, 71.3f, 79.9f };
        static const bool mod[8] = { false, true, false, true, true, false, true, false };
        static const float rates[8] = { 0.31f, 0.53f, 0.41f, 0.67f, 0.89f, 0.37f, 0.71f, 0.29f };
        fdn.setup(ms, mod, rates, fs);
        static const float dl[4] = { 4.71f, 3.59f, 12.73f, 9.31f }, dr[4] = { 4.97f, 3.37f, 11.87f, 9.97f };
        for (int i = 0; i < 4; ++i)
        {
            difL[i].set(dl[i] * 0.001f * fs, i < 2 ? 0.72f : 0.62f);
            difR[i].set(dr[i] * 0.001f * fs, i < 2 ? 0.72f : 0.62f);
        }
    }
    void clear() { for (auto& a : difL) a.clear(); for (auto& a : difR) a.clear(); fdn.clear(); }
    void tend(int n) { for (auto& a : difL) a.tend(n); for (auto& a : difR) a.tend(n); fdn.tend(n); }
    void control(float dwell, int n)            // dwell 0..1
    {
        const float size = 0.55f + 0.75f * dwell;
        const float rt = 0.35f * std::pow(40.0f, dwell);
        fdn.control(size, rt, 8500.0f - 2500.0f * dwell, 0.00035f * fs, 1.0f, n);
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        float l = inL * 0.5f, r = inR * 0.5f;
        for (auto& a : difL) l = a.run(l);
        for (auto& a : difR) r = a.run(r);
        fdn.process(l, r, oL, oR);
        oL = 1.8f * oL + 0.5f * l;     // the diffused input is the early sound
        oR = 1.8f * oR + 0.5f * r;
    }
};

// Dattorro plate (figure 1 and table 2 of "Effect Design Part 1", lengths at 29761 Hz, scaled to the host rate).
struct Plate
{
    Ap in1, in2, in3, in4;
    Ap tankApL, tankApR;          // modulated decay diffusers (672 / 908)
    Line dlyL1, dlyR1;            // 4453 / 4217
    Ap ap2L, ap2R;                // 1800 / 2656
    Line dlyL2, dlyR2;            // 3720 / 3163
    LP1 bw, dampL, dampR;
    Osc lfoL, lfoR;
    float r = 1.0f, decay = 0.5f, exc = 16.0f, fs = 48000.0f;
    float lenL1 = 0, lenR1 = 0, lenL2 = 0, lenR2 = 0, apL = 0, apR = 0;
    float fbL = 0.0f, fbR = 0.0f;  // tank ends (one sample old)

    static int sz(double n) { return (int)(n * kMaxFs / 29761.0) + 64; }
    void alloc()
    {
        in1.alloc(sz(142)); in2.alloc(sz(107)); in3.alloc(sz(379)); in4.alloc(sz(277));
        tankApL.alloc(sz(672 + 40)); tankApR.alloc(sz(908 + 40));
        dlyL1.alloc(sz(4453)); dlyR1.alloc(sz(4217)); ap2L.alloc(sz(1800)); ap2R.alloc(sz(2656));
        dlyL2.alloc(sz(3720)); dlyR2.alloc(sz(3163));
    }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        r = fs / 29761.0f;
        in1.set(142 * r, 0.75f); in2.set(107 * r, 0.75f); in3.set(379 * r, 0.625f); in4.set(277 * r, 0.625f);
        tankApL.set(672 * r, -0.7f); tankApR.set(908 * r, -0.7f);
        ap2L.set(1800 * r, 0.5f); ap2R.set(2656 * r, 0.5f);
        lenL1 = 4453 * r; lenR1 = 4217 * r; lenL2 = 3720 * r; lenR2 = 3163 * r;
        apL = 672 * r; apR = 908 * r;
        exc = 16.0f * r;
        lfoL.setHz(1.0f, fs); lfoR.setHz(0.77f, fs); lfoR.phase(1.3f);
        bw.a = lpCoef(10500.0f, fs);
        dampL.a = dampR.a = lpCoef(11000.0f, fs);
    }
    void tend(int n)
    {
        in1.tend(n); in2.tend(n); in3.tend(n); in4.tend(n); tankApL.tend(n); tankApR.tend(n);
        dlyL1.tend(n); dlyR1.tend(n); ap2L.tend(n); ap2R.tend(n); dlyL2.tend(n); dlyR2.tend(n);
    }
    void clear()
    {
        in1.clear(); in2.clear(); in3.clear(); in4.clear(); tankApL.clear(); tankApR.clear();
        dlyL1.clear(); dlyR1.clear(); ap2L.clear(); ap2R.clear(); dlyL2.clear(); dlyR2.clear();
        bw.z = dampL.z = dampR.z = 0.0f; fbL = fbR = 0.0f;
    }
    void control(float dwell, int /*n*/)
    {
        decay = 0.25f + 0.72f * std::pow(dwell, 0.7f);
        dampL.a = dampR.a = lpCoef(12000.0f - 5000.0f * dwell, fs);
        lfoL.renorm(); lfoR.renorm();
    }
    float tp(const Line& l, int at) const { return l.tap(1 + (int)((float)at * r)); }
    void process(float inL, float inR, float& oL, float& oR)
    {
        float x = bw.run(0.5f * (inL + inR));
        x = in4.run(in3.run(in2.run(in1.run(x))));
        // left half of the tank
        float a = x + decay * fbR;
        a = tankApL.runAt(a, apL + exc * (1.0f + lfoL.step()));
        const float d1 = dlyL1.tap((int)lenL1);
        dlyL1.push(a);
        float b = dampL.run(d1) * decay;
        b = ap2L.run(b);
        const float d2 = dlyL2.tap((int)lenL2);
        dlyL2.push(b);
        // right half
        float c = x + decay * fbL;
        c = tankApR.runAt(c, apR + exc * (1.0f + lfoR.step()));
        const float e1 = dlyR1.tap((int)lenR1);
        dlyR1.push(c);
        float e = dampR.run(e1) * decay;
        e = ap2R.run(e);
        const float e2 = dlyR2.tap((int)lenR2);
        dlyR2.push(e);
        fbL = d2; fbR = e2;
        // output taps (Dattorro table 2)
        oL = 0.6f * (tp(dlyR1, 266) + tp(dlyR1, 2974) - tp(ap2R.ln, 1913) + tp(dlyR2, 1996)
                     - tp(dlyL1, 1990) - tp(ap2L.ln, 187) - tp(dlyL2, 1066));
        oR = 0.6f * (tp(dlyL1, 353) + tp(dlyL1, 3627) - tp(ap2L.ln, 1228) + tp(dlyL2, 2673)
                     - tp(dlyR1, 2111) - tp(ap2R.ln, 335) - tp(dlyR2, 121));
    }
};

// One spring: loop delay, a chain of stretched first-order allpasses (z^-2) for the dispersion chirp, loop filters.
struct SpringLine
{
    static constexpr int kStages = 20;
    float x1[kStages] = {}, x2[kStages] = {}, y1[kStages] = {}, y2[kStages] = {};
    float a = 0.6f;
    Line loop;
    float len = 1000.0f, fb = 0.6f, hz = 0.0f, hpA = 0.01f, dripDepth = 4.0f;
    LP1 inLp, loopLp;
    Osc drip;

    void alloc() { loop.alloc((int)(0.06 * kMaxFs) + 64); }
    void prepare(float fs, float ms, float coef, float dripHz)
    {
        a = coef;
        len = ms * 0.001f * fs;
        inLp.a = lpCoef(4800.0f, fs);
        loopLp.a = lpCoef(3800.0f, fs);
        hpA = lpCoef(90.0f, fs);
        drip.setHz(dripHz, fs);
        dripDepth = 0.00012f * fs;
    }
    void tend(int n) { loop.tend(n); }
    void clear()
    {
        loop.clear();
        for (int k = 0; k < kStages; ++k) x1[k] = x2[k] = y1[k] = y2[k] = 0.0f;
        hz = 0.0f; inLp.z = loopLp.z = 0.0f;
    }
    float process(float x)
    {
        x = inLp.run(x);
        const float back = loop.tapf(len + dripDepth * (1.0f + drip.step()));
        float u = x + fb * back;
        for (int k = 0; k < kStages; ++k)
        {
            const float y = a * u + x2[k] - a * y2[k];
            x2[k] = x1[k]; x1[k] = u; y2[k] = y1[k]; y1[k] = y;
            u = y;
        }
        u = loopLp.run(u);
        hz += hpA * (u - hz);
        u = softClip(u - hz);
        loop.push(u);
        return u;
    }
};

struct Spring
{
    SpringLine sl, sr;
    void alloc() { sl.alloc(); sr.alloc(); }
    void prepare(float fs) { sl.prepare(fs, 36.7f, 0.60f, 0.9f); sr.prepare(fs, 41.3f, 0.63f, 1.17f); }
    void clear() { sl.clear(); sr.clear(); }
    void tend(int n) { sl.tend(n); sr.tend(n); }
    void control(float dwell, int /*n*/)
    {
        sl.fb = sr.fb = 0.42f + 0.48f * dwell;
        sl.drip.renorm(); sr.drip.renorm();
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        oL = 1.6f * sl.process(inL);
        oR = 1.6f * sr.process(inR);
    }
};

// ==================================================================================================================
// DARK algorithms
// ==================================================================================================================
struct ModVerb
{
    Ap difL[2], difR[2];
    Fdn8 fdn;
    Line wowL, wowR;
    Osc wow, flutter;
    Rng rng{ 0x51ED2701u };
    LP1 t1L, t2L, t1R, t2R, hissLp;
    float fs = 48000.0f, m = 0.0f;
    float drift = 0.0f, driftTgt = 0.0f, driftA = 0.0f;
    float wowDepth = 0.0f, flutDepth = 0.0f, center = 100.0f;
    float holdL = 0.0f, holdR = 0.0f, acc = 1.0f, holdStep = 1.0f;
    float qStep = 0.0f, hissAmp = 0.0f, popP = 0.0f, dropP = 0.0f;
    float popEnv = 0.0f, popDecay = 0.99f, dropGain = 1.0f, dropTgt = 1.0f, dropA = 0.01f;
    int dropLeft = 0;

    void alloc()
    {
        for (auto& a : difL) a.alloc((int)(0.012 * kMaxFs));
        for (auto& a : difR) a.alloc((int)(0.012 * kMaxFs));
        fdn.alloc((int)(0.0585 * kMaxFs) + (int)(0.006 * kMaxFs) + 64);
        wowL.alloc((int)(0.012 * kMaxFs)); wowR.alloc((int)(0.012 * kMaxFs));
    }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        static const float ms[8] = { 23.1f, 27.7f, 32.9f, 36.1f, 41.3f, 45.7f, 52.1f, 58.3f };
        static const bool mod[8] = { true, true, true, true, true, true, true, true };
        static const float rates[8] = { 0.43f, 0.61f, 0.37f, 0.83f, 0.53f, 0.97f, 0.29f, 0.71f };
        fdn.setup(ms, mod, rates, fs);
        static const float dl[2] = { 3.13f, 7.91f }, dr[2] = { 3.41f, 7.23f };
        for (int i = 0; i < 2; ++i) { difL[i].set(dl[i] * 0.001f * fs, 0.68f); difR[i].set(dr[i] * 0.001f * fs, 0.68f); }
        wow.setHz(0.47f, fs); flutter.setHz(8.7f, fs); flutter.phase(0.7f);
        hissLp.a = lpCoef(7000.0f, fs);
        popDecay = std::exp(-1.0f / (0.0016f * fs));
        dropA = lpCoef(300.0f, fs);
        driftA = lpCoef(0.35f, fs) * kCtl;
    }
    void tend(int n) { for (auto& a : difL) a.tend(n); for (auto& a : difR) a.tend(n); fdn.tend(n); wowL.tend(n); wowR.tend(n); }
    void clear()
    {
        for (auto& a : difL) a.clear();
        for (auto& a : difR) a.clear();
        fdn.clear(); wowL.clear(); wowR.clear();
        t1L.z = t2L.z = t1R.z = t2R.z = hissLp.z = 0.0f;
        holdL = holdR = 0.0f; acc = 1.0f; popEnv = 0.0f; dropGain = dropTgt = 1.0f; dropLeft = 0;
    }
    void control(float decay, float modify, int n)
    {
        m = modify;
        const float rt = 0.25f * std::pow(48.0f, decay);
        fdn.control(1.0f, rt, 6500.0f - 3200.0f * m, (0.0004f + 0.0030f * m) * fs, 1.0f, n);
        // tape: wow (with a random drift), flutter, bandwidth, sample-and-hold, bits, hiss, pops, drop-outs
        if (rng.uni() < 0.02f) driftTgt = rng.bi();
        drift += clampf(driftA, 0.0f, 1.0f) * (driftTgt - drift);
        wowDepth = std::pow(m, 1.2f) * 0.0035f * fs * (0.75f + 0.25f * drift);
        flutDepth = m * 0.00035f * fs;
        center = 0.0045f * fs + 0.00045f * fs;
        const float fc = 14000.0f * std::pow(0.2f, m);
        t1L.a = t2L.a = t1R.a = t2R.a = lpCoef(fc, fs);
        holdStep = 1.0f / (1.0f + 2.5f * m * m);
        qStep = m > 0.2f ? std::pow(2.0f, -(15.0f - 9.0f * (m - 0.2f) / 0.8f)) : 0.0f;
        hissAmp = 0.012f * m * m;
        popP = m * m * 5.0f / fs;
        dropP = m * m * m * 0.6f / fs;
        wow.renorm(); flutter.renorm();
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        float l = inL * 0.5f, r = inR * 0.5f;
        for (auto& a : difL) l = a.run(l);
        for (auto& a : difR) r = a.run(r);
        float fl, fr;
        fdn.process(l, r, fl, fr);
        // wow and flutter: one moving read head for both channels
        const float d = center + wowDepth * wow.step() + flutDepth * flutter.step();
        wowL.push(fl); wowR.push(fr);
        l = wowL.tapf(d); r = wowR.tapf(d);
        // bandwidth
        l = t2L.run(t1L.run(l)); r = t2R.run(t1R.run(r));
        // sample-and-hold (a lower, unsteady clock) and bit crush
        acc += holdStep;
        if (acc >= 1.0f) { acc -= 1.0f; holdL = l; holdR = r; }
        l = holdL; r = holdR;
        if (qStep > 0.0f) { l = std::floor(l / qStep + 0.5f) * qStep; r = std::floor(r / qStep + 0.5f) * qStep; }
        // hiss, pops, drop-outs
        if (hissAmp > 0.0f)
        {
            const float h = hissLp.run(rng.bi()) * hissAmp;
            l += h; r += h * 0.8f + rng.bi() * hissAmp * 0.2f;
        }
        if (popP > 0.0f && rng.uni() < popP) popEnv = (0.08f + 0.25f * rng.uni() * m) * (rng.uni() < 0.5f ? -1.0f : 1.0f);
        if (popEnv != 0.0f) { l += popEnv; r += popEnv * 0.7f; popEnv *= popDecay; if (std::fabs(popEnv) < 1e-5f) popEnv = 0.0f; }
        if (dropLeft > 0) { if (--dropLeft == 0) dropTgt = 1.0f; }
        else if (dropP > 0.0f && rng.uni() < dropP) { dropTgt = 0.12f; dropLeft = (int)((0.03f + 0.12f * rng.uni()) * fs); }
        dropGain += dropA * (dropTgt - dropGain);
        oL = 1.5f * l * dropGain; oR = 1.5f * r * dropGain;
    }
};

struct Shim
{
    std::vector<float> buf[2];
    int cap = 0, len[2] = { 0, 0 }, rec = 0, wpos = 0, rpos = 0, cycle = 0, period = 4800;
    bool frozen = false;
    float up = 0.0f, dn = 0.0f, fade = 64.0f, fs = 48000.0f, fbIn = 0.0f;
    // 0.1.2 fix (0.1.1 bug: SHIM, -1 oct, ~500 ms slices, a sound left on for a while grew louder and louder on
    // the left): softClip of the regenerated slice leaves a DC offset, the FDN rings DC ~11x (and its taps send that
    // to the left output only), and the feedback wrote it back into every slice. hpFb/hpIn are DC blockers (~25 Hz)
    // on the feedback and on the wash input. gov is a safety net that only acts when the loop runs near full scale.
    float loopPow = 0.0f, powA = 0.001f, gov = 1.0f, hpA = 0.003f, hpFb = 0.0f, hpIn = 0.0f;
    static constexpr float kFb = 0.3f, kGovRms = 0.5f;
    Fdn8 fdn;

    void alloc()
    {
        cap = (int)(6.05 * kMaxFs);
        buf[0].assign((size_t)cap + 2, 0.0f); buf[1].assign((size_t)cap + 2, 0.0f);
        fdn.alloc((int)(0.09 * kMaxFs) + (int)(0.004 * kMaxFs) + 64);
    }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        static const float ms[8] = { 37.3f, 43.9f, 51.1f, 57.7f, 63.1f, 69.7f, 77.9f, 86.3f };
        static const bool mod[8] = { true, false, true, false, true, false, true, false };
        static const float rates[8] = { 0.21f, 0.33f, 0.47f, 0.27f, 0.39f, 0.51f, 0.23f, 0.43f };
        fdn.setup(ms, mod, rates, fs);
        powA = lpCoef(2.0f, fs);
        hpA = lpCoef(25.0f, fs);
    }
    void tend(int n) { fdn.tend(n); }
    void clear()     // the slice buffers are not cleared (too big for one block): nothing plays until re-recorded
    {
        len[0] = len[1] = 0; rec = 0; wpos = rpos = cycle = 0; fbIn = 0.0f; loopPow = 0.0f; gov = 1.0f; hpFb = hpIn = 0.0f;
        fdn.clear();
    }
    void control(float decay, float modify, bool freeze, int n)
    {
        frozen = freeze;
        period = std::min(cap, std::max(64, (int)(0.03f * std::pow(200.0f, decay) * fs)));
        up = clampf((modify - 0.55f) / 0.45f, 0.0f, 1.0f);
        dn = clampf((0.45f - modify) / 0.45f, 0.0f, 1.0f);
        fdn.control(1.0f, 4.5f, 7000.0f, 0.0012f * fs, 1.0f, n);
        // governor: above ~-6 dBFS rms in the loop, regeneration backs off (soft, ~0.5 s)
        const float rmsLoop = std::sqrt(loopPow);
        const float want = rmsLoop > kGovRms ? kGovRms / rmsLoop : 1.0f;
        gov += 0.08f * (want * want - gov);
    }
    static float win(int i, int L, float F)
    {
        const float a = (float)i, b = (float)(L - 1 - i);
        const float m = a < b ? a : b;
        return m < F ? m / F : 1.0f;
    }
    void process(float x, float& oL, float& oR)
    {
        // the recording path takes the input plus some of the wash (so the sound keeps evolving)
        if (!frozen)
        {
            buf[rec][(size_t)wpos] = softClip(x + fbIn);
            if (++wpos >= period)
            {
                len[rec] = wpos; rec ^= 1; wpos = 0; rpos = 0; cycle = 0;
            }
        }
        const int p = rec ^ 1;
        const int L = len[p];
        float loop = 0.0f;
        if (L >= 16)
        {
            if (rpos >= L) { rpos = 0; ++cycle; }
            const float F = clampf((float)L * 0.125f, 8.0f, 0.015f * fs);
            const float* b = buf[p].data();
            const float w = win(rpos, L, F);
            const float base = b[rpos] * w;
            float o = base * (1.0f - 0.55f * (up + dn));
            if (up > 0.0f)
            {
                const int j = (int)(((int64_t)rpos * 2) % L);
                o += up * b[j] * win(j, L, F);
            }
            if (dn > 0.0f)
            {
                const float pos = ((float)rpos + (float)(cycle & 1) * (float)L) * 0.5f;
                const int i0 = (int)pos;
                const float fr = pos - (float)i0;
                const int i1 = i0 + 1 < L ? i0 + 1 : i0;
                o += dn * (b[i0] + (b[i1] - b[i0]) * fr) * w;
            }
            loop = o;
            ++rpos;
        }
        float rl, rr;
        float wash = loop * 0.45f + x * 0.2f;
        hpIn += hpA * (wash - hpIn); wash -= hpIn;
        fdn.process(wash, wash, rl, rr);
        loopPow += powA * (loop * loop - loopPow);
        const float fb = rl + rr;
        hpFb += hpA * (fb - hpFb);
        fbIn = kFb * gov * (fb - hpFb);
        oL = loop * 0.6f + rl * 0.9f;
        oR = loop * 0.6f + rr * 0.9f;
    }
};

struct Black
{
    Fdn8 tank[2];
    float outG[2] = { 0.0f, 0.0f }, outT[2] = { 0.0f, 0.0f }, agc[2] = { 1.0f, 1.0f }, rms[2] = { 0.0f, 0.0f };
    float fbT[2] = { 0.0f, 0.0f };
    int cur = -1, capLeft = 0, holdoff = 0;
    bool armed = true, never = false;
    float env = 0.0f, envRel = 0.999f, thr = 0.1f, inG = 0.0f, inA = 0.01f, outA = 0.001f, rmsA = 0.001f, agcA = 0.001f;
    float ref = 0.1f, vol = 1.0f, fs = 48000.0f;

    void alloc() { for (auto& t : tank) t.alloc((int)(0.102 * kMaxFs) + 64); }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        static const float ms[8] = { 41.1f, 47.9f, 56.3f, 63.7f, 71.9f, 83.3f, 91.7f, 101.9f };
        static const bool mod[8] = {};
        static const float rates[8] = { 1, 1, 1, 1, 1, 1, 1, 1 };
        for (auto& t : tank) t.setup(ms, mod, rates, fs);
        envRel = std::exp(-1.0f / (0.03f * fs));
        inA = lpCoef(60.0f, fs);
        outA = lpCoef(14.0f, fs);
        rmsA = lpCoef(3.0f, fs);
        agcA = lpCoef(1.5f, fs);
    }
    void tend(int n) { for (auto& t : tank) t.tend(n); }
    void clear()
    {
        for (auto& t : tank) t.clear();
        cur = -1; capLeft = holdoff = 0; armed = true; env = 0.0f; inG = 0.0f;
        for (int k = 0; k < 2; ++k) { outG[k] = outT[k] = 0.0f; agc[k] = 1.0f; rms[k] = 0.0f; fbT[k] = 0.0f; }
    }
    void control(float decay, float modify, int n)
    {
        never = decay >= 126.5f / 127.0f;
        thr = std::pow(10.0f, (-50.0f + 47.0f * clampf(decay * 127.0f / 126.0f, 0.0f, 1.0f)) / 20.0f);
        vol = 2.2f * std::pow(modify, 1.6f);
        for (int k = 0; k < 2; ++k) tank[k].control(1.0f, -1.0f, -1.0f, 0.0f, fbT[k], n, true);
    }
    void process(float x, float& oL, float& oR)
    {
        const float ax = std::fabs(x);
        env = ax > env ? ax : env * envRel;
        if (holdoff > 0) --holdoff;
        if (!armed && env < thr * 0.5f) armed = true;
        if (armed && !never && holdoff == 0 && env > thr)
        {
            const int old = cur;
            cur = cur < 0 ? 0 : cur ^ 1;
            if (old >= 0) { outT[old] = 0.0f; fbT[old] = 0.0f; }   // the old sound drains away
            fbT[cur] = 1.0f; outT[cur] = 1.0f; outG[cur] = 0.0f;   // drained: released >= 250 ms ago (holdoff)
            capLeft = (int)(0.45f * fs);
            holdoff = (int)(0.25f * fs);
            armed = false;
            ref = env; rms[cur] = 0.0f; agc[cur] = 1.0f;
        }
        float inTarget = 0.0f;
        if (capLeft > 0) { --capLeft; inTarget = 0.3f; ref = env > ref ? env : ref; }
        inG += inA * (inTarget - inG);
        oL = oR = 0.0f;
        for (int k = 0; k < 2; ++k)
        {
            if (outG[k] < 1e-5f && outT[k] == 0.0f && fbT[k] == 0.0f && k != cur) continue;   // idle, drained
            const float in = k == cur ? x * inG : 0.0f;
            float l, r;
            tank[k].process(in, in, l, r);
            outG[k] += outA * (outT[k] - outG[k]);
            if (k == cur)
            {
                rms[k] += rmsA * ((l * l + r * r) * 0.5f - rms[k]);
                const float target = clampf(ref * 0.4f, 0.02f, 0.4f);
                const float want = clampf(target / (std::sqrt(rms[k]) + 1e-6f), 0.05f, 8.0f);
                agc[k] += agcA * (want - agc[k]);
            }
            oL += l * outG[k] * agc[k];
            oR += r * outG[k] * agc[k];
        }
        oL *= vol; oR *= vol;
    }
};

// ==================================================================================================================
// The two channels
// ==================================================================================================================
struct DarkChannel
{
    ModVerb mod;
    Shim shim;
    Black black;
    Svf toneL, toneR;
    int prog = kMod, want = kMod;
    float fade = 1.0f, fadeStep = 0.002f, fs = 48000.0f;

    void alloc() { mod.alloc(); shim.alloc(); black.alloc(); }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        mod.prepare(fs); shim.prepare(fs); black.prepare(fs);
        fadeStep = 1.0f / (0.012f * fs);
    }
    void tend(int n) { mod.tend(n); shim.tend(n); black.tend(n); }
    void clear() { mod.clear(); shim.clear(); black.clear(); toneL.clear(); toneR.clear(); fade = 1.0f; prog = want; }
    void control(int program, float decay, float modify, float tone, bool shimFreeze, int n, bool jump)
    {
        want = program;
        if (jump) { prog = program; fade = 1.0f; }
        const float fc = 250.0f * std::pow(64.0f, tone);
        toneL.set(fc, 1.4f, fs); toneR.set(fc, 1.4f, fs);
        auto ctl = [&](int pg) {
            switch (pg)
            {
                case kMod: mod.control(decay, modify, n); break;
                case kShim: shim.control(decay, modify, shimFreeze || decay >= 126.5f / 127.0f, n); break;
                default: black.control(decay, modify, n); break;
            }
        };
        ctl(prog);
        if (want != prog) ctl(want);   // the incoming program is ready the moment the fade reaches the bottom
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        if (want != prog)
        {
            fade -= fadeStep;
            if (fade <= 0.0f)
            {
                fade = 0.0f; prog = want;
                switch (prog) { case kMod: mod.clear(); break; case kShim: shim.clear(); break; default: black.clear(); break; }
            }
        }
        else if (fade < 1.0f) fade = std::min(1.0f, fade + fadeStep);
        float l, r;
        switch (prog)
        {
            case kMod: mod.process(inL, inR, l, r); break;
            case kShim: shim.process(0.5f * (inL + inR), l, r); break;
            default: black.process(0.5f * (inL + inR), l, r); break;
        }
        oL = toneL.lp(l) * fade;
        oR = toneR.lp(r) * fade;
    }
};

struct WorldChannel
{
    Hall hall;
    Plate plate;
    Spring spring;
    Line preL, preR;
    Svf toneL, toneR;
    int prog = kHall, want = kHall;
    float fade = 1.0f, fadeStep = 0.002f, fs = 48000.0f, pre = 1.0f, preInc = 0.0f, intensity = 1.0f;

    void alloc() { hall.alloc(); plate.alloc(); spring.alloc(); preL.alloc((int)(0.21 * kMaxFs)); preR.alloc((int)(0.21 * kMaxFs)); }
    void prepare(float sampleRate)
    {
        fs = sampleRate;
        hall.prepare(fs); plate.prepare(fs); spring.prepare(fs);
        fadeStep = 1.0f / (0.012f * fs);
    }
    void tend(int n) { hall.tend(n); plate.tend(n); spring.tend(n); preL.tend(n); preR.tend(n); }
    void clear()
    {
        hall.clear(); plate.clear(); spring.clear(); preL.clear(); preR.clear(); toneL.clear(); toneR.clear();
        fade = 1.0f; prog = want;
    }
    void control(int program, float dwell, float tone, float preDelay, int n, bool jump)
    {
        want = program;
        if (jump) { prog = program; fade = 1.0f; }
        const float fc = 700.0f * std::pow(24.0f, tone) * (prog == kSpring ? 0.7f : 1.0f);
        toneL.set(fc, 0.6f, fs); toneR.set(fc, 0.6f, fs);
        const float tgt = clampf(preDelay * 0.2f * fs + 1.0f, 1.0f, (float)preL.size() - 4.0f);
        if (jump) { pre = tgt; preInc = 0.0f; }
        else preInc = (pre + (tgt - pre) * 0.25f - pre) / (float)n;
        intensity = 0.55f + 0.45f * std::sqrt(dwell);
        auto ctl = [&](int pg) {
            switch (pg)
            {
                case kHall: hall.control(dwell, n); break;
                case kPlate: plate.control(dwell, n); break;
                default: spring.control(dwell, n); break;
            }
        };
        ctl(prog);
        if (want != prog) ctl(want);
    }
    void process(float inL, float inR, float& oL, float& oR)
    {
        if (want != prog)
        {
            fade -= fadeStep;
            if (fade <= 0.0f)
            {
                fade = 0.0f; prog = want;
                switch (prog) { case kHall: hall.clear(); break; case kPlate: plate.clear(); break; default: spring.clear(); break; }
            }
        }
        else if (fade < 1.0f) fade = std::min(1.0f, fade + fadeStep);
        pre += preInc;
        preL.push(inL); preR.push(inR);
        const float l0 = preL.tapf(pre), r0 = preR.tapf(pre);
        float l, r;
        switch (prog)
        {
            case kHall: hall.process(l0, r0, l, r); break;
            case kPlate: plate.process(l0, r0, l, r); break;
            default: spring.process(l0, r0, l, r); break;
        }
        const float g = fade * intensity;
        oL = toneL.lp(l) * g;
        oR = toneR.lp(r) * g;
    }
};

// ==================================================================================================================
// BENT: per-channel damage (alias, bits, glitch, starve), chosen by the CHIP switch
// ==================================================================================================================
struct BendStage
{
    Rng rng;
    gc::Twin<float> gl, gr;
    int gmask = 0, gw = 0, gLen = 0, gStart = 0, gPos = 0, gReps = 0;
    bool gRev = false;
    float acc = 1.0f, holdL = 0.0f, holdR = 0.0f, holdStep = 1.0f, qStep = 0.0f, gP = 0.0f, starve = 0.0f;
    float env = 0.0f, envA = 0.01f, chop = 1.0f, chopT = 1.0f, chopA = 0.02f, glitch = 0.0f, fs = 48000.0f;
    int chopCnt = 0;

    explicit BendStage(uint32_t seed) : rng(seed) {}
    void alloc() { int n = 16; while (n < (int)(1.05 * kMaxFs)) n <<= 1; gl.assign((size_t)n, 0.0f); gr.assign((size_t)n, 0.0f); gmask = n - 1; }
    void prepare(float sampleRate) { fs = sampleRate; envA = lpCoef(20.0f, fs); chopA = lpCoef(600.0f, fs); }
    void clear()
    {
        gl.clear(); gr.clear();
        gw = gLen = gPos = gReps = 0; acc = 1.0f; holdL = holdR = 0.0f; env = 0.0f; chop = chopT = 1.0f; chopCnt = 0;
    }
    void tend(int n) { gl.tend(n); gr.tend(n); }
    void control(float alias, float bits, float glitchAmt, float starveAmt)
    {
        holdStep = 1.0f / (1.0f + 15.0f * alias);
        qStep = bits > 0.0f ? std::pow(2.0f, -(15.0f - 12.0f * bits)) : 0.0f;
        glitch = glitchAmt;
        gP = glitchAmt * glitchAmt * 3.0f / fs;
        starve = starveAmt;
    }
    void process(float& l, float& r)
    {
        // glitch: the read address jumps back and repeats a slice (sometimes backwards)
        gl[(size_t)gw] = l; gr[(size_t)gw] = r;
        gw = (gw + 1) & gmask;
        if (gReps > 0)
        {
            const int i = gRev ? gLen - 1 - gPos : gPos;
            const size_t at = (size_t)((gStart + i) & gmask);
            const float edge = (float)std::min(gPos, gLen - 1 - gPos);
            const float f = clampf(edge / (0.002f * fs), 0.0f, 1.0f);
            l = l * (1.0f - f) + gl[at] * f;
            r = r * (1.0f - f) + gr[at] * f;
            if (++gPos >= gLen) { gPos = 0; --gReps; }
        }
        else if (gP > 0.0f && rng.uni() < gP)
        {
            gLen = (int)((0.03f + 0.22f * rng.uni()) * fs);
            gStart = (gw - gLen) & gmask;
            gReps = 1 + (int)(rng.uni() * 5.0f);
            gRev = rng.uni() < 0.35f * glitch;
            gPos = 0;
        }
        // alias: the DSP clock divided down (sample-and-hold, no anti-alias filter)
        acc += holdStep;
        if (acc >= 1.0f) { acc -= 1.0f; holdL = l; holdR = r; }
        l = holdL; r = holdR;
        // bits: the converter's low bits cut
        if (qStep > 0.0f) { l = std::floor(l / qStep + 0.5f) * qStep; r = std::floor(r / qStep + 0.5f) * qStep; }
        // starve: a dying supply sags on loud passages and sputters
        if (starve > 0.0f)
        {
            env += envA * (std::fabs(l) + std::fabs(r) - env);
            if (--chopCnt <= 0)
            {
                chopCnt = (int)((0.003f + 0.03f * rng.uni()) * fs);
                chopT = rng.uni() < starve * 0.6f * std::min(1.0f, env * 4.0f) ? 0.0f : 1.0f;
            }
            chop += chopA * (chopT - chop);
            const float sag = chop / (1.0f + starve * 3.0f * env);
            l *= sag; r *= sag;
        }
    }
};

// ==================================================================================================================
// Engine
// ==================================================================================================================
struct Settings
{
    float decay = 64, mix = 64, dwell = 64, modify = 64, tone = 80, preDelay = 20;   // pedal values 0..127
    int darkProg = kMod, routing = kPara, worldProg = kHall;
    bool darkOn = false, worldOn = true, buffer = false, trails = false, shimFreeze = false;
    float width = 127, wetTrimDb = 0, dryTrimDb = 0, levelDb = 0;
    bool bend = false;
    float bAlias = 0, bBits = 0, bGlitch = 0, bStarve = 0, bCross = 0, bHowl = 0;   // 0..127
    int bChip = 1;                                                                     // 0 D, 1 both, 2 W
};

class Engine
{
public:
    Engine() : bendD_(0xB1ACC0DEu), bendW_(0x0DDBA11u)
    {
        dark_.alloc(); world_.alloc(); bendD_.alloc(); bendW_.alloc();
        prepare(48000.0f);
    }

    void prepare(float sampleRate)
    {
        fs_ = sampleRate > 1000.0f ? sampleRate : 48000.0f;
        dark_.prepare(fs_); world_.prepare(fs_); bendD_.prepare(fs_); bendW_.prepare(fs_);
        smA_ = lpCoef(1.0f / 0.035f, fs_ / (float)kCtl);
        gateA_ = lpCoef(160.0f, fs_);
        reset();
    }

    void reset()
    {
        dark_.clear(); world_.clear(); bendD_.clear(); bendW_.clear(); howl_.clear();
        first_ = true; ctl_ = 0;
        gInD_ = gInW_ = gOutD_ = gOutW_ = 0.0f;
        dryG_ = 1.0f; wetG_ = 0.0f; lastD_ = lastW_ = lastWet_ = 0.0f;
    }

    void set(const Settings& s) { s_ = s; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        dark_.tend(n); world_.tend(n); bendD_.tend(n); bendW_.tend(n);
        for (int i = 0; i < n; ++i)
        {
            if (ctl_ <= 0) { control(); ctl_ = kCtl; }
            --ctl_;
            const float xl = inL[i], xr = inR[i];
            float x = 0.5f * (xl + xr) + 1e-18f;                            // the pedal is mono in (+ anti-denormal)
            if (bendOn_ && howlAmt_ > 0.0f) x += softClip(howlAmt_ * howl_.bp(lastWet_));

            gInD_ += gateA_ * (tInD_ - gInD_);
            gInW_ += gateA_ * (tInW_ - gInW_);
            gOutD_ += oAD_ * (tOutD_ - gOutD_);
            gOutW_ += oAW_ * (tOutW_ - gOutW_);

            float xd = x, xw = x;
            if (bendOn_ && crossAmt_ > 0.0f) { xd = softClip(x + crossAmt_ * lastW_); xw = softClip(x + crossAmt_ * lastD_); }

            float dL, dR, wL, wR;
            if (s_.routing == kDtoW)
            {
                dark_.process(xd * gInD_, xd * gInD_, dL, dR);
                bendDark(dL, dR);
                const float sL = dL * gOutD_ + xw * (1.0f - gInD_), sR = dR * gOutD_ + xw * (1.0f - gInD_);
                world_.process(sL * gInW_, sR * gInW_, wL, wR);
                bendWorld(wL, wR);
            }
            else if (s_.routing == kWtoD)
            {
                world_.process(xw * gInW_, xw * gInW_, wL, wR);
                bendWorld(wL, wR);
                const float sL = wL * gOutW_ + xd * (1.0f - gInW_), sR = wR * gOutW_ + xd * (1.0f - gInW_);
                dark_.process(sL * gInD_, sR * gInD_, dL, dR);
                bendDark(dL, dR);
            }
            else
            {
                dark_.process(xd * gInD_, xd * gInD_, dL, dR);
                bendDark(dL, dR);
                world_.process(xw * gInW_, xw * gInW_, wL, wR);
                bendWorld(wL, wR);
            }
            dL *= gOutD_; dR *= gOutD_; wL *= gOutW_; wR *= gOutW_;
            float wetL = dL + wL, wetR = dR + wR;
            if (bendOn_) { lastD_ = 0.5f * (dL + dR); lastW_ = 0.5f * (wL + wR); lastWet_ = 0.5f * (wetL + wetR); }
            // width (0 = the pedal's mono), trims, mix, level
            const float mid = 0.5f * (wetL + wetR), side = 0.5f * (wetL - wetR) * width_;
            wetL = mid + side; wetR = mid - side;
            dryG_ += gateA_ * (tDry_ - dryG_);
            wetG_ += gateA_ * (tWet_ - wetG_);
            outL[i] = (xl * dryG_ + wetL * wetG_) * level_;
            outR[i] = (xr * dryG_ + wetR * wetG_) * level_;
        }
    }

    float sampleRate() const { return fs_; }

private:
    void bendDark(float& l, float& r) { if (bendOn_ && s_.bChip != 2) bendD_.process(l, r); }
    void bendWorld(float& l, float& r) { if (bendOn_ && s_.bChip != 0) bendW_.process(l, r); }

    void control()
    {
        auto sm = [&](float& v, float target) { v = first_ ? target : v + smA_ * (target - v); };
        sm(decay_, s_.decay / 127.0f); sm(mix_, s_.mix / 127.0f); sm(dwell_, s_.dwell / 127.0f);
        sm(modify_, s_.modify / 127.0f); sm(tone_, s_.tone / 127.0f); sm(pre_, s_.preDelay / 127.0f);
        dark_.control(s_.darkProg, s_.decay >= 126.5f ? 1.0f : decay_, modify_, tone_, s_.shimFreeze, kCtl, first_);
        world_.control(s_.worldProg, dwell_, tone_, pre_, kCtl, first_);

        // channel gates: input follows the footswitch; output too, unless TRAILS lets the tail ring on.
        // BUFFER makes bypass a smooth fade (the pedal's click-less buffered bypass); off = a fast fade (relay).
        tInD_ = s_.darkOn ? 1.0f : 0.0f;
        tInW_ = s_.worldOn ? 1.0f : 0.0f;
        tOutD_ = (s_.darkOn || s_.trails) ? 1.0f : 0.0f;
        tOutW_ = (s_.worldOn || s_.trails) ? 1.0f : 0.0f;
        const float fadeHz = (s_.buffer || s_.trails) ? 12.0f : 300.0f;
        oAD_ = oAW_ = lpCoef(fadeHz, fs_);
        // MIX: dry at unity until the last bit of the sweep, then gone; wet rises from nothing at full CCW.
        // Both channels off = the pedal is bypassed: unity dry (plus trails, if on).
        const float m = mix_;
        const float wet = std::pow(clampf(m / 0.9f, 0.0f, 1.0f), 1.3f);
        float dry = m <= 0.88f ? 1.0f : 0.5f + 0.5f * std::cos(kPi * clampf((m - 0.88f) / 0.1f, 0.0f, 1.0f));
        if (!s_.darkOn && !s_.worldOn) dry = 1.0f;
        tDry_ = dry * std::pow(10.0f, s_.dryTrimDb / 20.0f);
        tWet_ = wet * std::pow(10.0f, s_.wetTrimDb / 20.0f);
        width_ = s_.width / 127.0f;
        level_ = std::pow(10.0f, s_.levelDb / 20.0f);
        if (first_) { gInD_ = tInD_; gInW_ = tInW_; gOutD_ = tOutD_; gOutW_ = tOutW_; dryG_ = tDry_; wetG_ = tWet_; }

        // BENT
        bendOn_ = s_.bend;
        if (bendOn_)
        {
            const float al = s_.bAlias / 127.0f, bi = s_.bBits / 127.0f, gl = s_.bGlitch / 127.0f, st = s_.bStarve / 127.0f;
            bendD_.control(al, bi, gl, st);
            bendW_.control(al, bi, gl, st);
            crossAmt_ = 0.9f * s_.bCross / 127.0f;
            howlAmt_ = 1.8f * s_.bHowl / 127.0f;
            howl_.set(650.0f + 500.0f * modify_, 3.0f, fs_);
        }
        else { crossAmt_ = howlAmt_ = 0.0f; lastD_ = lastW_ = lastWet_ = 0.0f; }
        first_ = false;
    }

    Settings s_;
    DarkChannel dark_;
    WorldChannel world_;
    BendStage bendD_, bendW_;
    Svf howl_;
    float fs_ = 48000.0f, smA_ = 0.1f, gateA_ = 0.01f, oAD_ = 0.01f, oAW_ = 0.01f;
    float decay_ = 0.5f, mix_ = 0.5f, dwell_ = 0.5f, modify_ = 0.5f, tone_ = 0.5f, pre_ = 0.0f;
    float gInD_ = 0, gInW_ = 0, gOutD_ = 0, gOutW_ = 0, tInD_ = 0, tInW_ = 0, tOutD_ = 0, tOutW_ = 0;
    float dryG_ = 1, wetG_ = 0, tDry_ = 1, tWet_ = 0, width_ = 1, level_ = 1;
    float crossAmt_ = 0, howlAmt_ = 0, lastD_ = 0, lastW_ = 0, lastWet_ = 0;
    bool bendOn_ = false, first_ = true;
    int ctl_ = 0;
};

}  // namespace nw
