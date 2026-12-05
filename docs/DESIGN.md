# Netherworld engineering notes

Signal flow, algorithms, identity, skin, CPU and limits. Read this before you change the code.

## Sources

* The published manual of the Dark World pedal: programs, routing, the Mix curve, Dwell and Pre-Delay, the dip
  switches, ramping and expression, the momentary footswitches, presets and the MIDI CC map.
* Product photos for the panel layout.
* The plate: Jon Dattorro, "Effect Design, Part 1: Reverberator and Other Filters", J. Audio Eng. Soc. 45(9), 1997.

## Identity (do not change)

* uid `NthW`, slug `netherworld`, catalog id `netherworld`.
* 47 parameters in the order of `src/nw_params.h`. Add new parameters at the end only.
* Knob FX (MPC Sample): Mix, Dwell, Decay; with Shift: Dark On, Modify, Tone.
* Parameter 0 is Level (dB). The host changes parameter 0 on load, and Level has no side effects.

## DSP (`src/nw_engine.h`)

* The input is summed to mono for both channels. The stereo dry path is not changed.
* Control rate: one step every 32 samples. All buffers are allocated in the constructor, sized for 96 kHz.
* HALL: an 8-line Hadamard feedback delay network (FDN) with input diffusers. The diffused input also goes to the
  output, so that the pre-delay time is correct.
* PLATE: Dattorro's tank.
* SPRING: two loops, each with 20 stretched allpass filters (the chirp), a loop low-pass and a soft clip.
* MOD: a modulated FDN, then a tape stage: wow, flutter, sample-and-hold, bit loss, hiss, pops and drop-outs.
* SHIM: two slice buffers (6 s each). They swap every Decay period (0.03 s x 200^d). The octave-up and octave-down
  reads run at 2x and 0.5x speed; Modify mixes them in. Decay at 126.5 or more freezes the slices.
* BLACK: two lossless FDN tanks (gain exactly 1, integer lengths, no damping, no modulation). A capture starts
  0.45 s after the input goes above the Decay threshold (-50 dB to -3 dB), with a 0.25 s hold-off. The tanks
  crossfade. An automatic gain control sets the captured level. A program change sets the new program's state
  immediately.
* Level matching: Hall x1.8, Spring x1.6, MOD x1.5. All programs are within a few dB (-6 dB to -9 dB re input).
* Bypass: with both channels off, the output is the dry input at default Level and trims (a DSP test checks this).
  A channel fades in and out with a 12 Hz smoother when Buffer or Trails is on, and with 300 Hz when they are off.
  Trails closes the reverb input but lets the tail ring.
* BENT: Alias, Bit Drop, Glitch and Starve change the channel(s) that Chip selects. Crosstalk and Howl work only
  while Bend is on. The bends use their own random number generators. With Bend off, the output is bit-identical to
  the output with no bends (a DSP test checks this).

## Ramping and expression (`src/Netherworld.cpp`)

* Ramp time: 0.2 s to 30 s (exponential).
* Without Bounce, the ramp runs once when a channel turns on, then holds. With Bounce, it is a triangle wave.
* With both channels off, the ramp resets.
* Sweep Top: from the knob to 127. Sweep Bottom: from 0 to the knob. Rise = clockwise, Fall = counter-clockwise.
* EXP ON: Expression replaces the ramp position. With no target dips on, Expression moves Decay (Rise, Bottom).
* MoTB: `on = footswitch != (MoTB dip && Hold)`. The skin presses Hold with `ResetOnGestureEnd/Parameter N`.

## Threads

* The plugin never calls the host and never writes its own parameters.
* The skin draws the LEDs from the footswitch and preset parameters.
* SAVE L and SAVE R act on each change of their parameter.
* prepare() and reset() only set a flag. The audio thread prepares or resets the engine at the start of the next
  block.
* The preset slots load through a staging buffer that the audio thread takes over.

## Skin (`tools/make_skin.py`, `tools/bent_board.py`, `tools/bent_spec.py`)

* Page size 1280 x 628.
* PEDAL: the pedal face (624 x 616) and the OUTBOARD panel. Four Q-Link columns ("Bank Direction": "Column"): Dark
  strip, centre strip, World strip, outboard column. `pedal_qrects()` fits each frame around its controls with a
  10 px gap on each side.
* DIPS: the two dip banks. Q-Links in rows of four ("RowTopDown"), because the dip switches are a horizontal strip.
* BENT: cyan board, bat mascot, REV GC-16. Two rows of four panels; each row is one Q-Link bank ("RowTopDown").
* Toggle legends are touch buttons (one radio button for each position) over the printed legend.
* `check_layout()` stops the build if a Q-Link frame cuts a PEDAL control, or if a PEDAL control is outside its own
  frame.

## CPU

* Desktop (x86): about 1.0 % to 1.4 % of one core per instance with both channels on.
* MPC: not measured.

## Open items

* The momentary footswitches (`ResetOnGestureEnd`) are not tested on an MPC.
* The LED colours are not checked against the real pedal.
* CPU load on the MPC is not measured.
* Nobody has compared the programs with the real pedal.
