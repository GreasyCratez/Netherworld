# Netherworld manual

Netherworld is a Dark World-style dual channel reverb effect for standalone MPCs. It has two reverb channels, Dark
and World. You can use one channel, or both channels in parallel or in series. Not affiliated with or endorsed by the
makers of the original hardware.

## 1. Signal flow

```
in L/R --+---------------------------------------------- dry (stereo) ------------------------+
         +-- mono sum --+-- DARK  (MOD | SHIM | BLACK) -- low-pass (TONE) --+               |
                        +-- WORLD (pre-delay -- HALL | PLATE | SPRING) -----+ routing        |
                                                         wet -- width -- wet trim -- MIX --- + -- level -- out
```

* The dry signal stays stereo. The reverbs get a mono sum of the input.
* The footswitches turn each channel on and off. When both channels are off, the output is the dry input.

## 2. Pages

The plugin has three pages: PEDAL, DIPS and BENT. On the PEDAL page, each Q-Link bank is one column of the screen,
read from top to bottom. The DIPS and BENT pages use rows of four, read from left to right.

### 2.1 PEDAL

The left part is the pedal face. The right part is the OUTBOARD panel, with the controls that the plugin adds.

| Bank 1 (Dark strip) | Bank 2 (centre strip) | Bank 3 (World strip) | Bank 4 (outboard) |
|---|---|---|---|
| Decay | Mix | Dwell | Ramp Time |
| Modify | Tone | Pre-Delay | Expression |
| Dark Prog | Routing | World Prog | Width |
| Dark On | Preset | World On | Level |

Pedal face controls:

| Control | Range | Default | What it does |
|---|---|---|---|
| Decay | 0-127 | 64 | Dark channel. MOD: reverb time, 0.25 s to 12 s. SHIM: slice length, 30 ms to 6 s; 127 = Freeze. BLACK: capture threshold, -50 dB to -3 dB; 127 = Locked (no new capture). |
| Mix | 0-127 | 64 | Wet level. The dry signal stays at full level up to about 112, then fades out. |
| Dwell | 0-127 | 64 | World channel size, decay and intensity together. HALL: 0.35 s to 14 s. |
| Modify | 0-127 | 64 | Dark channel. MOD: tape damage (wow, flutter, hiss, bit loss, drop-outs). SHIM: below 57 adds the octave down, above 70 adds the octave up. BLACK: level of the frozen sound; 0 = silent. |
| Tone | 0-127 | 80 | Low-pass filter on both channels. Dark: 250 Hz to 16 kHz. World: 700 Hz to 16.8 kHz (SPRING is darker). |
| Pre-Delay | 0-127 | 16 | World channel pre-delay, 0 ms to 200 ms. |
| Dark Prog | MOD, SHIM, BLACK | MOD | Dark channel program. Touch a printed name to select it. |
| Routing | PARA, D>W, W>D | PARA | PARA: the channels side by side. D>W: Dark into World. W>D: World into Dark. |
| World Prog | HALL, PLATE, SPRING | HALL | World channel program. |
| Dark On | Off, On | Off | Footswitch D. Turns the Dark channel on and off. |
| World On | Off, On | On | Footswitch W. Turns the World channel on and off. |
| Preset | L, LIVE, R | LIVE | Preset toggle. L and R play the stored slots. LIVE plays the controls. |

OUTBOARD controls:

| Control | Range | Default | What it does |
|---|---|---|---|
| Ramp Time | 0.2 s to 30 s | 2.45 s | Time of one ramp sweep. |
| Expression | 0-127 | 0 | Expression position (heel = 0, toe = 127). Works only when EXP ON is on. |
| EXP ON (Exp Active) | Off, On | Off | Expression moves the ramp targets instead of the ramp. With no target dips on, it moves Decay. |
| Width | 0-127 | 127 | Stereo width of the wet signal. 0 = mono, 127 = 100 %. |
| Level | -24 dB to +6 dB | 0 dB | Output level. |
| WET (Wet Trim) | -12 dB to +12 dB | 0 dB | Internal trimmer for the wet level. |
| DRY (Dry Trim) | -12 dB to +12 dB | 0 dB | Internal trimmer for the dry level. |
| SAVE L, SAVE R | button | - | Stores the current sound in slot L or slot R. |

The SIGNAL PATH diagram shows the routing. Each channel box lights when its channel is on.

### 2.2 DIPS

Two banks of eight dip switches. Each row of four switches is one Q-Link bank, read from left to right.

| Row | Switch 1 | Switch 2 | Switch 3 | Switch 4 |
|---|---|---|---|---|
| Left bank 1-4 | Exp Mix | Exp Dwell | Exp Modify | Exp Tone |
| Left bank 5-8 | Exp PD | Bounce | MoTB D | MoTB W |
| Right bank 1-4 | Rise Mix | Rise Dwell | Rise Modify | Rise Tone |
| Right bank 5-8 | Rise PD | Buffer | Trails | Sweep |

| Switch | Values | Default | What it does |
|---|---|---|---|
| Exp Mix, Exp Dwell, Exp Modify, Exp Tone, Exp PD | Off, On | Off | On: this knob is a ramp target. It ramps, or it follows Expression when EXP ON is on. |
| Bounce | Off, On | Off | Off: one ramp, then hold. On: the ramp goes up and down for as long as a channel is on. |
| MoTB D, MoTB W | Off, On | Off | On: the footswitch is momentary. Hold it to change the channel state. Release it to go back. |
| Rise Mix ... Rise PD | Fall, Rise | Fall | Direction of the ramp for that knob. Rise = clockwise, Fall = counter-clockwise. |
| Buffer | Off, On | Off | On: the footswitches fade the channel in and out with no click. |
| Trails | Off, On | Off | On: the reverb tail continues after you turn the channel off. |
| Sweep | Bottom, Top | Bottom | Range of the ramp. Top: from the knob up to 127. Bottom: from 0 up to the knob. |

The page also shows short notes for each switch and the pedal CC map (see [CC-MAP.md](CC-MAP.md)).

### 2.3 BENT

Circuit bends on the plugin's own circuit board. These controls have no CC on the pedal. While Bend is off, the
bends have no effect and the output is the same as with all bends at 0.

| Row | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| Top | Alias | Bit Drop | Glitch | Starve |
| Bottom | Crosstalk | Howl | Chip | Bend |

| Control | Range | Default | What it does |
|---|---|---|---|
| Alias | Stock, /1.1 to /16 | Stock | Divides the DSP clock. The sound gets sample-and-hold steps and aliasing. |
| Bit Drop | Stock, 15.9 to 4 bits | Stock | Removes low bits from the converter. Tails get grainy. |
| Glitch | Off, 1-100 % | Off | The delay memory read address jumps back and repeats a slice, sometimes in reverse. |
| Starve | Off, 1-100 % | Off | Lowers the supply voltage. Loud passages sag and drop out. |
| Crosstalk | Off, 1-100 % | Off | Each channel leaks into the other channel. |
| Howl | Off, 1-100 % | Off | Feeds the output back to the input through a resonant filter. Modify sets the filter frequency (650 Hz to 1150 Hz). |
| Chip | D, BOTH, W | BOTH | The channel that Alias, Bit Drop, Glitch and Starve change. |
| Bend | Off, On | Off | Turns all the bends on. Off = the stock sound. |

## 3. Preset slots

The preset toggle works like the toggle on the pedal.

* SAVE L and SAVE R store what you hear in slot L or slot R.
* Set the toggle to L or R to play that slot. The controls on the screen do not move.
* Move a control to take that control back from the slot.
* Set the toggle to LIVE to play all the controls as they are.
* The project saves the slots and the held values.
* A slot does not store the footswitches, Level, Expression, EXP ON or the trimmers.

## 4. Programs

| # | Program | What it is |
|---|---|---|
| 1 | Init | All defaults: World channel, HALL. |
| 2 | Velvet Hall | Long hall with a dark tone. |
| 3 | Tin Plate | Bright plate. |
| 4 | Surf Tank | Spring with a bright tone. |
| 5 | Worn Tape Room | MOD alone, heavy tape damage. |
| 6 | Glitch Halo | Short SHIM slices with the octave up, into a hall. |
| 7 | Undertow | Long SHIM slices with the octave down, in parallel with a plate. |
| 8 | Black Ice | BLACK alone: loud notes freeze. |
| 9 | Frozen Nave | BLACK into a long hall. |
| 10 | Tape Into Hall | MOD into HALL. |
| 11 | Hall Into Tape | HALL into MOD. |
| 12 | Breathing Room | Mix and Dwell bounce up and down. |
| 13 | Slow Bloom | Mix ramps up when the channel turns on. |
| 14 | Spring Into Black | SPRING into BLACK. |
| 15 | Bent: Dying Battery | MOD with Starve and Bit Drop. |
| 16 | Bent: Chip Glitch | SHIM with Glitch and Alias. |
| 17 | Bent: Howler | MOD and PLATE in parallel, with Howl and Crosstalk. |

## 5. Procedures

### 5.1 Store and recall a sound

1. Set the controls for the sound.
2. Push SAVE L on the OUTBOARD panel.
3. Change the controls for a second sound.
4. Push SAVE R.
5. Set the Preset toggle to L or R to play each sound.
6. Set the Preset toggle to LIVE to go back to the controls.

### 5.2 Make the wet signal swell in

1. Set Mix to the highest wet level that you want.
2. On the DIPS page, turn on Exp Mix (left bank, switch 1).
3. Set Rise Mix (right bank, switch 1) to Rise.
4. Set Sweep to Bottom.
5. Set Ramp Time on the OUTBOARD panel.
6. Turn both footswitches off. This resets the ramp.
7. Turn a footswitch on. Mix ramps from 0 to the knob.

### 5.3 Move the reverb continuously

1. Turn on the ramp target dips for the knobs that you want to move.
2. Turn on Bounce.
3. Set Ramp Time to the speed that you want.

### 5.4 Freeze a sound

1. Set Dark Prog to SHIM.
2. Turn on footswitch D.
3. Turn Decay to 127. The current slices loop until you turn Decay down.

Or, with BLACK:

1. Set Dark Prog to BLACK.
2. Set Decay to the level of the notes that must start a capture.
3. Play a loud note. The sound rings until the next loud note.
4. Turn Decay to 127 to keep the current sound.

### 5.5 Control the expression with a Q-Link

1. Turn on EXP ON on the OUTBOARD panel.
2. Turn on the target dips on the DIPS page (or none, to move Decay).
3. Turn the fourth bank's second Q-Link (Expression) on the PEDAL page.

## 6. Limits

* The reverbs get a mono sum of the input. The dry signal stays stereo.
* Effect plugins get no MIDI on the MPC, and the MPC does not pass MIDI from plugins. The plugin cannot control the
  real pedal. The knob values are the pedal's CC values, so an MPC MIDI track can control the pedal
  ([CC-MAP.md](CC-MAP.md)).
* There is no tap tempo and no MIDI clock.
* The momentary footswitches (MoTB) use a skin feature that has not been tested on an MPC.
* The LED colours on the skin come from photos. They are not checked against the real pedal.
* The algorithms follow the descriptions in the pedal's manual. They are not a copy of the pedal's code. The sound has
  the same character, but it is not identical.
* Plugin-only controls: Ramp Time, Width, Level and the trimmers. On the pedal, Decay sets the ramp time in a second
  mode, and the trimmers are inside the case.

## 7. CPU

* Desktop (x86): about 1.0 % to 1.4 % of one core per instance with both channels on.
* MPC: not measured. Expect a higher figure on the MPC's ARM processor.
