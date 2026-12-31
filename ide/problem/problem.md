# GaraVoce, level 1: the voice of the platform

Gara de Nord in Bucharest replaces the cabinets that drive its platform loudspeakers. (The refit, the
cabinet and its figures are invented for this lab.) The sound reaches a cabinet over a kilometre of old
copper beside the railway's 25 kV supply. It picks up the hum of the 50 Hz grid, and a whine between 5 and 7 kHz from the
converters of modern locomotives. The same loudspeakers carry the evacuation messages: every word must arrive.

The cabinet has a microcontroller without a floating-point unit, slowed to 16 million instructions a second so
that it runs for hours on battery. **You write its audio path**: samples in, two filters, samples out, every 8 ms, for ever.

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
| exact output | both filters of sections 3 and 4 calculated without any rounding, then limited once |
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

## 3. The low-pass filter

A low-pass filter with 63 coefficients keeps speech (300 to 3,400 Hz) and removes the whine. With the input x and the
coefficients h[0] to h[62], the output sample n is

    y[n] = h[0] x[n] + h[1] x[n-1] + ... + h[62] x[n-62]

The coefficients are `gara_fir` in `src/coeffs.c`, in q15. The input goes on from block to block: the first outputs of a block need
the last inputs of the block before. Before the first block the input was 0.

Two facts for your calculation: the magnitudes of the 63 coefficients add up to 63958, so the output can be up to 1.952 times as large as
the largest input; and this filter does not limit it: its result is a 32-bit number in steps of a sample, because the next filter
needs the true value.

## 4. The notch, and the limit

The hum is at 50 Hz, give or take 0.2. A notch at 50 Hz with a width of 20 Hz removes it. With the input x (the output of the
low-pass filter) and its own output y:

    y[n] = b0 x[n] + b1 x[n-1] + b0 x[n-2] - b1 y[n-1] - a2 y[n-2]

    b0 = 0.996088350    b1 = -1.991792689    a2 = 0.992176700

The numbers are in `include/gara_audio.h`. **You choose how many bits you keep of them, and of the outputs that are fed back.** Both matter
more than in the filter before. The notch is as narrow as 20 Hz in 16,000, so a small change of a coefficient moves it away from the hum. And what
is rounded away in y comes back with the next sample, and the one after it: with too few bits the filter goes on sounding for ever when the
input has long been silent. The compiler works out a constant expression like `(int32_t)(0.5 * 1024)` itself; no floating point is left in the firmware.

Before the first block all x and y were 0. As before, the notch goes on from block to block, and its output may be beyond 16 bits.

Last of all, and only then, each sample is limited to the 16-bit range (`q15_sat`) and goes into `tx`. A value that wraps around turns a
loud word into a bang.

How you round is up to you.

## 5. Your functions

| File | Function | |
|---|---|---|
| `src/q15.c` | `q15_sat` | limits a 32-bit value to the 16-bit range |
| `src/fir_state.h` | `struct fir` | what the filter remembers from block to block. It belongs in here: two filters must not mix |
| `src/fir.c` | `fir_reset`, `fir_block` | forget the past; filter 128 samples |
| `src/notch_state.h` | `struct notch` | what the notch remembers. The same rule |
| `src/notch.c` | `notch_reset`, `notch_block` | forget the past; take the hum out of 128 samples, in place |
| `src/engine.c` | `engine_start`, `engine_work` and the interrupt | send the right half through both filters and the limit at the right time, and report it |

`include/gara_audio.h` has their declarations with comments. You may add files to `src/`. `include/`, `src/main.c`, `src/codec.c`,
`src/coeffs.c`, `prj.conf` and `CMakeLists.txt` are given: the grader puts its own copies in place, so changes there have no
effect.

You may work in the interrupt or in the thread that calls `engine_work`. Let the processor sleep while there is nothing
to do (`k_sem_take` does): the cabinet runs on battery, and a loop that only waits also makes the simulation slow.

## 6. How you are graded

Your code is built, and all your functions but those of `engine.c` are called on the host with values drawn for each run. An output of
`fir_block` may differ from the exact one by 1 step, one of `notch_block` by 4. If the build or a host test fails, the run ends there. Then the cabinet runs for 12 s of simulated
time with this recording:

| Time | Passage |
|---|---|
| 0 to 1 s | silence |
| 1 to 4 s | first announcement: speech at -20 dBFS, whine and hum at -20 dBFS each |
| 4 to 6 s | silence |
| 6 to 8 s | loud passage: a square wave at full scale, 700 to 1,100 Hz. The exact output goes beyond the 16-bit range |
| 8 to 12 s | quiet announcement: speech at -30 dBFS, whine and hum at -20 dBFS each |

The speech is a stand-in (noise with the rhythm of syllables). It, the frequencies and the exact start of the passages are drawn for each run.
The simulator records what the codec plays and when you call `codec_done`. What your firmware prints is shown in the report
and not graded. The first 0.1 s are
not judged, nor are the first 320 ms of each passage for all checks but `block-deadline`: that is how long the notch takes to forget the passage before.

| Check | Passes when |
|---|---|
| `build` | the firmware compiles |
| `native-tests` | your functions return the right values on the host |
| `trusted-inputs` | your build left the grader's files alone |
| `run-completes` | the simulation reached its end. A run may use 280 s of processor time of the emulator (the reference has needed up to 12 s, and a design that polls the status register without sleeping up to 55 s). A run stopped at this limit before half of its virtual time fails; one stopped at half or later is not judged: the grading machine was probably busy, so run it again; if that happens every time, your firmware keeps the processor busy somewhere. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address |
| `stream-order` | in every half second of both announcements the output is the exact output 256 samples after the input (error at least 10 dB smaller than the signal), not that of another half |
| `block-deadline` | `codec_done` is called exactly once for every filled half, less than 8 ms after its interrupt, and no sample of the half changes after that |
| `filter-accuracy` | the error is at most -80 dBFS in each announcement |
| `whine-rejection` | in both announcements at most -45 dBFS of the whine is left, and the speech is as loud as in the exact output, within 1 dB |
| `hum-rejection` | in both announcements at most -45 dBFS of the hum is left, and the speech is as loud as in the exact output, within 1 dB |
| `idle-noise` | the error is at most -80 dBFS in the silence at the start and between the announcements, and the announcement before was played |
| `loud-passage` | the error is at most -80 dBFS in the loud passage: every sample outside the range is limited |

Why these numbers: the codec's own noise is at -80 dBFS, and the filter must not be the worse of the two. A listener loses no
word when the noise is 15 dB below the speech; the quietest announcement is at -30 dBFS, so whine and hum may be at -45 dBFS
each.

The report has the recording (`capture.wav`) and what your cabinet played (`dac.wav`): listen to them. If it
says **void**, the platform failed, not you. Run again.

## 7. Where to start

1. `q15_sat`. Then run `tests/run.sh`: it tries a few samples on your computer in a second. Add your own to
   `tests/test_samples.c`; the grader has more.
2. `fir_block` for one block that starts from silence. Do the sum of section 3 on paper: how large can it become
   while you add, and does that fit your variable?
3. The past: what must `struct fir` keep?
4. `notch_block`. Work out how many bits y needs before you write it: how large can it become, and what does 0.5 of its last bit do after a thousand
   rounds of feedback?
5. `engine.c`. Copy the input to the output first, without the filters, and listen: that shows whether the halves are right.
6. Then the filters in the cabinet. How long does it take? The report says when each half became final.

- `renode/README.md` describes the emulated hardware.
- `docs/hints.md` has hints, from gentle to specific.
