// nw_params.h - Netherworld parameter list and its map onto the Dark World pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin and the Q-Links depend on it). Only ever append.
//
// Knob parameters hold the pedal's own MIDI value (0..127). The pedal's CC map (MIDI manual): 14 Decay, 15 Mix,
// 16 Dwell, 17 Modify, 18 Tone, 19 Pre-Delay, 21 Dark program, 22 routing, 23 World program (1 / 2 / 3 = left /
// middle / right), 100 Expression, 103 bypass (127 both on, 85 D only, 45 W only, 0 both off). The dip switches have
// no CCs on the pedal. kCC below is that map (-1 = plugin only); docs/CC-MAP.md shows it for driving the real pedal.

#pragma once

namespace nwp {

enum P
{
    kLevel,                                   // 0: master output (the host nudges parameter 0 on load: harmless)
    // --- the pedal face -------------------------------------------------------------------------------------------
    kDecay, kMix, kDwell,                     // top knob row:     DECAY (RAMP), MIX, DWELL
    kModify, kTone, kPreDelay,                // middle knob row:  MODIFY, TONE, PRE-DELAY
    kDarkProg, kRouting, kWorldProg,          // toggles:          MOD/SHIM/BLACK, PARA/D>W/W>D, HALL/PLATE/SPRING
    kDarkOn, kWorldOn, kPreset,               // footswitches D and W, the lower (preset) toggle
    // --- dip switches: left bank (expression / ramp targets + Bounce, MoTB D, MoTB W) -----------------------------
    kDipMix, kDipDwell, kDipModify, kDipTone, kDipPD, kDipBounce, kDipMotbD, kDipMotbW,
    // --- dip switches: right bank (rise / fall per target + Buffer, Trails, Sweep) --------------------------------
    kRiseMix, kRiseDwell, kRiseModify, kRiseTone, kRisePD, kDipBuffer, kDipTrails, kDipSweep,
    // --- plugin extras (the pedal's EXP/CV jack, internal trimmers, stereo, preset save) --------------------------
    kRampTime, kExpression, kExpActive, kWidth, kWetTrim, kDryTrim, kDarkHold, kWorldHold, kSaveL, kSaveR,
    // --- BENT page: circuit bends, all inert while Bend is down -------------------------------------------------------
    kBAlias, kBBits, kBGlitch, kBStarve, kBCross, kBHowl, kBChip, kBend,
    kNumParams
};

constexpr int kCC[kNumParams] = {
    -1,
    14, 15, 16,
    17, 18, 19,
    21, 22, 23,
    -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, 100, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace nwp
