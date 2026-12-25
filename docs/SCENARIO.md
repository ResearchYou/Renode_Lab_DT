# GaraVoce: design

Why the scenario is built as it is. The participant's text is [problem.md](../ide/problem/problem.md), evidence and margins are in
[INSTRUCTOR.md](INSTRUCTOR.md), the design spec with its simulation is `factory/plans/garavoce/` on the branch `dev/scenario-factory`.

## 1. Parts

```
 capture.s16 --> [ GaraCodec.cs, trusted ] --IRQ 62--> [ STM32F4 at 16 MIPS, participant ]
 (from the seed)  |  bus master:                          rx[256], tx[256] in SRAM
 dac.s16     <----+  writes rx, fetches tx
 events.log  <----+  when filled, when final, what changed afterwards
```

| File | Job |
|---|---|
| [gv_plan.py](../trusted/model/gv_plan.py) | draws the recording |
| [GaraCodec.cs](../trusted/model/GaraCodec.cs) | the codec; the only source of evidence |
| [codec_twin.py](../trusted/model/codec_twin.py) | the same codec in Python, for predictions without Renode |
| [suite.py](../trusted/native/suite.py), [driver.c](../trusted/native/driver.c) | host suite, judged outside the participant's process |
| [checks.py](../trusted/tools/checks.py) | the checks of the run |
| [grade.py](../trusted/tools/grade.py) | one graded run, in the order of labkit's SANDBOX.md |
| [given/](../trusted/given), [given_l2/](../trusted/given_l2) | the files the grader puts back, the second over the first at level 2; `tests/sync_given.sh` copies them to starters and references |
| [make_patches.py](../tests/mutations/make_patches.py) | the wrong solutions as edits; it writes the patches |

Both levels run the same model, checks and suite; `levels/N/LEVEL` in the image says which level it is. The starter of level 2 (`levels/2/firmware`) is the
solution of level 1, so an image holds only the folder of its own level.

The STM32F4 of Renode has no I2S model, so the codec moves its data itself. Its clock starts at power-on and never stops: silent, crashed or
restarted firmware still gives a complete record. One thing in the stimulus follows the firmware: a clock loss waits, for at most 15 ms, for its drawn position in the buffer, which
depends on the millisecond in which the firmware started the codec.

Of the participant's tree only `src/` is built. A `Kconfig` can run commands and a board file could switch on the floating-point unit.

## 2. The recording

Everything is drawn from the seed before Renode starts; the seed is drawn after the last participant process is dead.

| Drawn | Range |
|---|---|
| whine | 5,000 to 7,000 Hz, any phase |
| grid | 49.8 to 50.2 Hz, any phase; level 1 has the tone at 50 Hz, level 2 also the third and fifth harmonic |
| square wave of the loud passage | 700 to 1,100 Hz |
| start of all passages but the first | 1 to 127 samples after the full second, so none begins at the edge of a block |
| speech | noise from 300 to 3,400 Hz with a 4 Hz envelope |
| level 2: six gains | one of 0.25 and 0.5 in the loud passage, then five in the quiet announcement from 0.25, 0.5, 1, 2; always one step from one extreme to the other; each time within 0.3 s |
| level 2: two clock losses | 30 to 60 ms; the first while half 0 is filled, the second while half 1 is; one of them 2 or 3 ms after an interrupt, while the reference works, the other 5 to 7 ms after one |

## 3. Requirements and where the limits come from

| Requirement | Limit | Reason | Failure rate of a correct solution |
|---|---|---|---|
| delay | 256 samples | the double buffer: 128 to capture, 128 until played | 0 |
| a half is final | 8 ms after its interrupt | 128 / 16,000 Hz: then the codec fetches its first samples | 0; run time hardly depends on the data |
| error | -80 dBFS | the codec's own noise, a figure of the story; the filter must not be the worse of the two | 0; one rounding gives at most 1 step of the allowed 3.28 |
| whine left | -45 dBFS | speech loses nothing at 15 dB above the noise (IEC 60268-16, quoted from memory), and the quietest speech is at -30 dBFS | 0; at least 70 dB of attenuation |
| hum left | -45 dBFS | as the whine; the grid is drawn within 0.2 Hz, the largest steady deviation of the European grid | 0; the exact notch leaves about -54 dBFS |
| silence | -80 dBFS | as the error. A rounded feedback stands still 1297 units of its last bit away from 0: 5.1 steps with 8 more bits, 1.3 with 10 | 0 |
| gain ramp (2) | -55 dBFS in its block | 25 dB below the quietest announcement: the 15 dB of the whine and 10 more, chosen, for a click can fall between words | 0; one sample late passes |
| clock loss (2) | 240 zeros, exact again after 250 ms | what `tx` holds when the clock is back; a leftover in the slowest notch falls by 136 dB in 250 ms | 0 |
| host suite | 1 step for the low-pass filter and the gain, 4 for one notch, 6 for three | every way of rounding, and 10 more bits in the feedback | 0 of the drawn suites in MEASUREMENTS.md |
| limiting | the 16-bit range | the codec's range; judged through the error in the loud passage and exactly in the host suite | 0 |

The exact output starts as a sum of whole numbers; notches and gain follow in double precision with the nine digits of the statement. No passage is judged in its first 320 ms: 20 time
constants of the slowest notch, after which nothing of the passage before is left in the output.

The nearest wrong values on offer: 8 more bits in the notch (`guard_8`); a ramp of 64 samples (`ramp_64`); a gain one block late; `q15_sat` at 32766, 32767, 32768 and their negatives (host suite); a 12-bit output, 4.6 steps of error (`output_12_bit`); a
whine 24 dB down (`whine_24_db`); a level 1.2 dB low; a filter that takes 8.5 ms (`fir_three_times`).

The checks overlap on purpose: a wrong filter often fails three. Each names another cause, and `filter-accuracy` alone would tell a
participant with swapped halves nothing.

## 4. What the build changed against the spec

- **8 ms, not 9.** In the spec's order of a burst (fetch `tx`, write `rx`, move on) a half would be free for 9 ms and the limit of 8 ms would have no
  reason. The codec now moves on before it fetches. The path stays 256 samples long.
- **The clock-loss flag comes at the loss.** Raised at the return it is too late: the first burst fetches 16 old samples before any instruction runs
  (run gv01-spike1). New sound then begins 240 samples after the first burst, not 256, for the captured millisecond counts in the 256.
- **Baseline** is `build` and `trusted-inputs`: the kit adds the second, and the starter's red host suite ends its run.
- **Two checks more**, `trusted-inputs` and `run-completes`, both from the kit.
- **No numpy.** Whole numbers and the standard library do for both levels, so the image needs no extra package.
- **The level split.** See section 5.

## 5. The two levels, and why the notch moved

First built, level 1 was 30 typed lines with nine checks: probably too easy to measure anything. The numbers for the alternatives:

| | Level 1 | Level 2 |
|---|---|---|
| as first built | 30 lines, 9 checks | (on paper) three notches, gain, clock loss |
| one notch at level 1, **built** | 54 lines, 11 checks: `hum-rejection` and `idle-noise` are new | 40 lines, 13 checks: `gain-ramp` and `clock-loss` are new |

54 lines are far below the 150 that would have been too many, and the two new decisions (bits of the coefficients, bits of the feedback) are the ones the spec calls the
lesson of the whole scenario. Level 2 keeps two more notches, the gain with one limit at the end, and the loss of the clock. Its starter shows how a notch is done, so its
own difficulty lies in the last two.

`fir_block` gives 32 bits without a limit at both levels, so that the interface does not change: limiting between the filters is a mutant (`clip_between`), and
`q15_sat` has its place at the end.
