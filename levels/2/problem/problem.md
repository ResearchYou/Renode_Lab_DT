# GaraVoce, level 2: gain and power cuts

Gara de Nord in Bucharest replaces the cabinets that drive its platform loudspeakers. (The refit, the
cabinet and its figures are invented for this lab.) The sound reaches a cabinet over a kilometre of old
copper beside the railway's 25 kV supply. It picks up the hum of the 50 Hz grid, and a whine between 5 and 7 kHz from the
converters of modern locomotives. The same loudspeakers carry the evacuation messages: every word must arrive.

The cabinet has a microcontroller without a floating-point unit, slowed to 16 million instructions a second so
that it runs for hours on battery. The audio path of level 1 works: the starter holds a solution of it. **Three things are missing.** The hum of the grid has
overtones. The operator turns the volume up and down, and that must not click. And when the cabinet switches from mains to battery its codec
loses its clock for a moment: it must not repeat a scrap of an old message afterwards.

## 1. Words

| Term | Meaning |
|---|---|
| sample | one signed 16-bit number, -32768 to 32767; 16,000 of them are one second |
| half, block | 128 samples, 8 ms: one half of a buffer |
| filled | the codec has written the last sample of a half of `rx` and raises its interrupt |
| final | you have called `codec_done` for a half of `tx`: it no longer changes until it has been played |
| q15 | a whole number that stands for itself divided by 32768. The coefficient 16384 means 0.5 |
| limit (saturate) | replace a value above 32767 by 32767, and one below -32768 by -32768 |
| rms | square root of the mean of the squares: the size of a signal |
| dBFS | the size of a signal against full scale: 20 log10(rms / 32768). An rms of 3277 is -20 dBFS, one of 3.3 is -80 dBFS |
| notch | a filter that removes one frequency and lets the others pass |
| feedback | a filter that uses its own earlier outputs |
| step | the distance between two neighbouring sample values: 1 |
| exact output | the filters of section 3 and the gain of section 4 calculated without any rounding, then limited once |
| gain | the factor for the volume, as a whole number: 4096 is 1.0 |
| ramp | a gain that moves in a straight line from one value to the next |
| error | your output minus the exact output |

## 2. The codec

The codec turns sound into numbers and back. It moves its data itself (direct memory access): it writes
what it hears into your array `rx` and plays what it finds in your array `tx`. Both hold 256 samples. Half 0 is samples 0 to
127, half 1 is samples 128 to 255.

Once every millisecond the codec
1. writes the 16 samples it has just heard to its position in `rx`,
2. moves its position on by 16 samples, from the end back to the start,
3. fetches the 16 samples at the new position of `tx` and plays them during the next millisecond.

When step 2 leaves a half, that half of `rx` is **filled**: the codec sets a bit in its status, `CODEC_HALF0` or
`CODEC_HALF1`, and raises its interrupt. It then works in the other half for 8 ms, and this half of both arrays is
yours. After 8 ms it fetches the first samples of this half of `tx`. By then the result must be there:

```
time (ms)      0        8        16       24       32
codec in     half 0 | half 1 | half 0 | half 1 | ...
you work on           half 0 | half 1 | half 0 | ...
```

So each half must be filtered from `rx` into the *same* half of `tx`, and the sound comes out 256 samples after it
went in. When a half is final, call `codec_done(half)`, once. The functions are in `include/gara_codec.h`.

## 3. The filters

The low-pass filter of level 1 stays as it is (`src/fir.c`): 63 coefficients, a 32-bit result in steps of a sample, not limited.

The hum is at 50, 150 and 250 Hz: the frequency of the grid, give or take 0.2 Hz, and its third and fifth harmonic. **Three notches** remove it, one after the
other. Each has the formula of level 1, with its input x and its output y:

    y[n] = b0 x[n] + b1 x[n-1] + b0 x[n-2] - b1 y[n-1] - a2 y[n-2]

| Notch | b0 | b1 | a2 |
|---|---|---|---|
| 50 Hz | 0.996088350 | -1.991792689 | 0.992176700 |
| 150 Hz | 0.994143941 | -1.984839416 | 0.988287882 |
| 250 Hz | 0.992207064 | -1.974858631 | 0.984414127 |

The starter has the first one. All three belong into `notch_block`.

## 4. The gain, and power cuts

**The gain.** `codec_gain()` gives the gain of the half that was filled last; 4096 is 1.0. It goes from 1024 to 8192. When it changes, the new gain is
reached linearly over the 128 samples of that half: with the old gain g and the new gain G, sample i (0 to 127) is multiplied by

    g + (G - g) (i + 1) / 128

At the start the gain is 1.0. A ramp that runs one sample late is as good. The signal is limited **once, after the gain**: a loud passage that the
operator turns down must come out clean.

**A power cut.** The codec's clock stands still for 30 to 60 ms. At that moment
1. the codec sets `CODEC_LOST` in its status, clears the two other bits, and raises its interrupt;
2. it plays silence and hears nothing; `codec_done` has no effect;
3. when the clock is back it starts again at the beginning of `rx` and `tx` with the next burst, without another interrupt. The next half that is filled is half 0.

What is in `tx` by then will be played: 240 samples until the first new half comes, for the first burst moves on before it
fetches. They must all be 0. The power goes when it likes, also while you work on a half.

Whether the filters keep their past or start from zeros is up to you: after 250 ms nobody can tell.

## 5. Your functions

| File | What is there | What is missing |
|---|---|---|
| `src/q15.c`, `src/fir.c`, `src/fir_state.h` | finished | |
| `src/notch.c`, `src/notch_state.h` | the notch at 50 Hz | 150 and 250 Hz |
| `src/gain.c`, `src/gain_state.h` | only the limit | `gain_reset`, `gain_block`: the ramp. What the gain remembers belongs into `struct gain` |
| `src/engine.c` | the double buffer of level 1 | the gain of each half, the power cut |

You may change every one of them. `include/gara_audio.h` has their declarations with comments. You may add files to `src/`. `include/`, `src/main.c`, `src/codec.c`,
`src/coeffs.c`, `prj.conf` and `CMakeLists.txt` are given: the grader puts its own copies in place, so changes there have no
effect.

You may work in the interrupt or in the thread that calls `engine_work`. Let the processor sleep while there is nothing
to do (`k_sem_take` does): the cabinet runs on battery, and a loop that only waits also makes the simulation slow.

## 6. How you are graded

Your code is built, and all your functions but those of `engine.c` are called on the host with values drawn for each run. An output of
`fir_block` may differ from the exact one by 1 step, one of `notch_block` by 6, one
of `gain_block` by 1 step and what a ramp one sample late makes. If the build or a host test fails, the run ends there. Then the cabinet runs for 16 s of simulated
time with this recording:

| Time | Passage |
|---|---|
| 0 to 1 s | silence |
| 1 to 4 s | first announcement: speech at -20 dBFS, whine at -20 dBFS, hum at -20, -26 and -30 dBFS |
| 4 to 6 s | silence |
| 6 to 8 s | loud passage: a square wave at full scale, 700 to 1,100 Hz. The filters' result goes beyond the 16-bit range. The gain goes down at about 7 s |
| 8 to 12 s | quiet announcement: speech at -30 dBFS, whine and hum as before. Five new gains |
| 12 to 16 s | announcement with power cuts: speech at -20 dBFS, whine and hum as before. Two power cuts, one while each half is filled |

The speech is a stand-in (noise with the rhythm of syllables). It, the frequencies, the exact start of the passages, the gains, the power cuts and their times are drawn for each run.
The simulator records what the codec plays and when you call `codec_done`. What your firmware prints is shown in the report
and not graded. The first 0.1 s are
not judged, nor are the first 320 ms of each passage for all checks but `block-deadline`: that is how long the notches take to forget the passage before.

| Check | Passes when |
|---|---|
| `build` | the firmware compiles |
| `native-tests` | your functions return the right values on the host |
| `trusted-inputs` | your build left the grader's files alone |
| `run-completes` | the simulation reached its end. A run may use 280 s of processor time of the emulator (the reference has needed up to 14 s, and a design that polls the status register without sleeping up to 64 s). A run stopped at this limit before half of its virtual time fails; one stopped at half or later is not judged: the grading machine was probably busy, so run it again; if that happens every time, your firmware keeps the processor busy somewhere. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address |
| `stream-order` | in every half second of both announcements the output is the exact output 256 samples after the input (error at least 10 dB smaller than the signal), not that of another half |
| `block-deadline` | `codec_done` is called exactly once for every filled half, less than 8 ms after its interrupt, and no sample of the half changes after that. A half that was due during a power cut does not count |
| `filter-accuracy` | the error is at most -80 dBFS in each announcement, up to the first power cut. Halves with a ramp do not count here |
| `whine-rejection` | in both announcements at most -45 dBFS of the whine is left, and the speech is as loud as in the exact output, within 1 dB |
| `hum-rejection` | in both announcements at most -45 dBFS of the hum is left, and the speech is as loud as in the exact output, within 1 dB |
| `idle-noise` | the error is at most -80 dBFS in the silence at the start and between the announcements, and the announcement before was played |
| `loud-passage` | the error is at most -80 dBFS in the loud passage: every sample outside the range is limited, after the gain |
| `gain-ramp` | the codec hands over five new gains in the quiet announcement; in each half with a ramp the error is at most -55 dBFS |
| `clock-loss` | after each power cut the first 240 samples are 0, and from 250 ms after the return on the error is at most -80 dBFS |

Why these numbers: the codec's own noise is at -80 dBFS, and the filter must not be the worse of the two. A listener loses no
word when the noise is 15 dB below the speech; the quietest announcement is at -30 dBFS, so whine and hum may be at -45 dBFS
each. A click can fall between two words, so it must be 10 dB lower still: -55 dBFS.

The report has the recording (`capture.wav`) and what your cabinet played (`dac.wav`): listen to them. If it
says **void**, the platform failed, not you. Run again.

## 7. Where to start

1. `tests/run.sh` tries a few samples on your computer in a second. In the starter the last tests fail. Add your own to `tests/test_samples.c`; the
   grader has more.
2. The other two notches. What must each remember?
3. `gain_block`. How many bits has the product of a sample and a gain on the ramp?
4. The gain in `engine.c`.
5. The power cut. Draw it first: the interrupt can come while `engine_work` is in the middle of a half. Who writes to `tx` last?

- `renode/README.md` describes the emulated hardware.
- `docs/hints.md` has hints, from gentle to specific.
