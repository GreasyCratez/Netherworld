# Netherworld CC map

This map comes from the MIDI section of the Dark World pedal's manual. `src/nw_params.h` (`kCC`) holds the same
map. Each knob parameter holds the value that the pedal expects on that CC. You can send a value from the plugin to
the pedal with no change. The pedal uses MIDI channel 2 by default (the DIPS page shows "CH 2").

| Plugin parameter | CC | Values the pedal reads | What to send |
|---|---|---|---|
| Decay | 14 | 0-127 | the knob value |
| Mix | 15 | 0-127 | the knob value |
| Dwell | 16 | 0-127 | the knob value |
| Modify | 17 | 0-127 | the knob value |
| Tone | 18 | 0-127 | the knob value |
| Pre-Delay | 19 | 0-127 | the knob value |
| Dark Prog (MOD / SHIM / BLACK) | 21 | 1 / 2 / 3 = left / middle / right | 1 / 2 / 3 |
| Routing (PARA / D>W / W>D) | 22 | 1 / 2 / 3 | 1 / 2 / 3 |
| World Prog (HALL / PLATE / SPRING) | 23 | 1 / 2 / 3 | 1 / 2 / 3 |
| Expression | 100 | 0-127 | the knob value |
| Dark On + World On (footswitches) | 103 | 127 both on, 85 Dark only, 45 World only, 0 both off | one of these four |

These controls have no CC on the pedal: the dip switches, Ramp Time, EXP ON, Width, Level, the trimmers, SAVE L,
SAVE R and all BENT controls. They are in the plugin only.

## Control the pedal from the MPC

Effect plugins get no MIDI on the MPC, and the MPC does not pass MIDI from plugins. Netherworld cannot control the
pedal. To control the pedal with the same layout as the PEDAL page, do these steps:

1. Make a MIDI track on the MPC.
2. Set its output to the MIDI port of the pedal, channel 2.
3. Assign the Q-Links to the CCs below. Each column is one Q-Link bank, read from top to bottom.

| Bank 1 (Dark strip) | Bank 2 (centre strip) | Bank 3 (World strip) |
|---|---|---|
| CC 14 Decay | CC 15 Mix | CC 16 Dwell |
| CC 17 Modify | CC 18 Tone | CC 19 Pre-Delay |
| CC 21 Dark program (1-3) | CC 22 Routing (1-3) | CC 23 World program (1-3) |
| CC 103 footswitches | - | - |

Put CC 100 Expression on a free Q-Link.

This setup is not tested with a real pedal. The CC numbers come from the manual.
