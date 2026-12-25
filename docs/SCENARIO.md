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
| [given/](../trusted/given) | the files the grader puts back; `tests/sync_given.sh` copies them to starter and reference |

The STM32F4 of Renode has no I2S model, so the codec moves its data itself. Its clock starts at power-on and never stops: silent, crashed or
restarted firmware still gives a complete record, and no stimulus depends on what the firmware does.

Of the participant's tree only `src/` is built. A `Kconfig` can run commands and a board file could switch on the floating-point unit.

## 2. The recording

Everything is drawn from the seed before Renode starts; the seed is drawn after the last participant process is dead.

| Drawn | Range |
|---|---|
| whine | 5,000 to 7,000 Hz, any phase |
| square wave of the loud passage | 700 to 1,100 Hz |
| start of all passages but the first | 1 to 127 samples after the full second, so none begins at the edge of a block |
| speech | noise from 300 to 3,400 Hz with a 4 Hz envelope |

## 3. Requirements and where the limits come from

| Requirement | Limit | Reason | Failure rate of a correct solution |
|---|---|---|---|
| delay | 256 samples | the double buffer: 128 to capture, 128 until played | 0 |
| a half is final | 8 ms after its interrupt | 128 / 16,000 Hz: then the codec fetches its first samples | 0; run time hardly depends on the data |
| error | -80 dBFS | the codec's own noise, a figure of the story; the filter must not be the worse of the two | 0; one rounding gives at most 1 step of the allowed 3.28 |
| whine left | -45 dBFS | speech loses nothing at 15 dB above the noise (IEC 60268-16, quoted from memory), and the quietest speech is at -30 dBFS | 0; at least 70 dB of attenuation |
| limiting | the 16-bit range | the codec's range; judged through the error in the loud passage and exactly in the host suite | 0 |

The exact output is a sum of whole numbers, so the grader has no rounding of its own. The error is judged over whole passages; the 64
samples after the loud passage still belong to it, because the filter remembers 62.

The nearest wrong values on offer: `q15_sat` at 32766, 32767, 32768 and their negatives (host suite); a 12-bit output, 4.6 steps of error (`output_12_bit`); a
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
- **No numpy.** Whole numbers and the standard library do for level 1, so the image needs no extra package.
- **`idle` settling time** of 320 ms is not needed at level 1: the filter forgets after 62 samples.

## 5. Level 2, on paper

Not built. Its starter is the reference of level 1 with stubs for three files; the estimate is 135 typed lines (the spec's 225 less the 92 it gave level 1).

| Part | Task | Check | Limit |
|---|---|---|---|
| `notch.c` | three notches at 50, 150 and 250 Hz: choose format of coefficients and state | `hum-rejection` | hum at most -45 dBFS |
| | no limit cycle in silence | `idle-noise` | -80 dBFS; 8 guard bits fail, 10 pass |
| `gain.c` | a new gain is reached linearly over one block, and the signal is limited once, after the gain | `gain-ramp` | error at most -55 dBFS |
| `recover.c` | after a loss of the clock no scrap of the old message | `clock-loss` | the first 240 samples zero, level 1's error limit again after 250 ms |

- `fir_block` gets a second form with a 32-bit output (`fir_block_wide`): limiting between the stages is a mutant.
- The codec already has the clock loss (`Losses`), shown in gv01-spike1 with two losses of 41 and 37 ms: afterwards every sample was again 256
  late. The gain register is not written.
- The recording gets hum, a passage from 12 to 16 s, and the settling time of the notches: 320 ms after each start are not judged.
- `toggle_half`, a firmware that counts halves instead of reading the status, is correct at level 1 and wrong here.
- Numbers for all of this: `sim.py` of the spec.
