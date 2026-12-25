# GaraVoce for the instructor

What the grader looks at, who can write it, how far a correct solution stays from each limit, and what to expect. How it
is built is in [SCENARIO.md](SCENARIO.md), runs are in [MEASUREMENTS.md](MEASUREMENTS.md), hints in [hints.md](hints.md), wrong
solutions with their predicted checks in [EXPECTED](../tests/mutations/EXPECTED).

## Evidence: who writes it

GaraCodec, a trusted model outside the emulated processor, writes `dac.s16` (every sample it fetched from `tx`) and `events.log`
(when each half was filled, when `codec_done` came, whether a fetched sample differs from the copy taken at `codec_done`). It has a clock
of its own that starts at power-on, so both files are complete whatever the firmware does. The exact output is computed by the
grader, in whole numbers, from the recording it drew.

| Check | Evidence | Can the participant write it? |
|---|---|---|
| `build` | exit code of `west build` and the ELF fetched from the sandbox | No. No ELF, no pass |
| `native-tests` | answers of their functions, compared outside their process with values drawn per run | No. Their code gives answers, never the verdict |
| `trusted-inputs` | SHA-256 of the grader's files before and after | No. The build runs as another user |
| `run-completes` | how Renode ended, its processor time, the codec's last line | No. They can end a run early, and then fail |
| `stream-order` | `dac.s16` against the exact output | Only by playing sound, which is the task |
| `block-deadline` | `events.log` | Only by what they really report and when. The times are the simulator's |
| `filter-accuracy` | `dac.s16` against the exact output | As `stream-order` |
| `whine-rejection` | `dac.s16`, the drawn frequency of the whine | As `stream-order` |
| `loud-passage` | `dac.s16` against the exact output | As `stream-order` |

**Checks whose evidence the participant can write: 0 of 9.** What the firmware prints is shown and not read.

Left open, and no forgery: a participant can switch on the floating-point unit with assembler, or answer the host suite from
code that is right only there. The first still has to meet every requirement; the second fails in the run (`arm_*` in EXPECTED).

## Margins

Written by `python3 tests/margins.py` from the host twin, not from Renode. "Steps" are steps of the 16-bit output: -80 dBFS is an rms of 3.28 steps,
-45 dBFS one of 184. The time is the one Renode measured. Where each limit comes from is in SCENARIO.md, section 3.

<!-- margins -->
| Check | Quantity | Limit | Worst | Margin |
|---|---|---|---|---|
| `stream-order` | error against the signal | < -10 dB | -70.6 | 606% |
| `block-deadline` | longest time to codec_done | < 8 ms | 2.83 | 65% |
| `filter-accuracy` | largest error | < 3.277 steps rms | 0.29 | 91% |
| `whine-rejection` | whine left | < 184.3 steps rms | 0.986 | 99% |
| `whine-rejection` | speech level off by | < 1 dB | 0 | 100% |
| `loud-passage` | largest error | < 3.277 steps rms | 0.254 | 92% |
<!-- /margins -->

The error of a correct solution is one rounding: at most 0.5 steps, 1 step when it rounds down. No draw changes that. What is left of the whine follows from
the coefficients: they attenuate 5 to 7 kHz by 70 dB or more. So the failure rate of a correct solution is 0 and does not depend on the seed.

## What a solution takes

**30 typed lines** from starter to reference (rule of the persona rounds: `q15.c` 6, `fir.c` 13, `engine.c` 9, `fir_state.h` 2). The spec
estimated 92.

**This level is probably too easy for a persona round to measure anything.** Its difficulty is in five decisions, not in typing: the
width of the sum, one rounding, the past, the half, the order of work and report. It suits a first lab on real-time audio. If all sessions pass at the
first run, move a 50 Hz notch and the check `idle-noise` down from level 2, as SCENARIO.md says.

## Where people will get stuck (from the mutants; no session has run yet)

| They see | Cause |
|---|---|
| `filter-accuracy` -60 dBFS | each product is shifted instead of the sum |
| `filter-accuracy` about -26 dBFS, first wrong sample is 0 to 61 of a block | the past is lost at the edge of a block |
| red only in `loud-passage` | cast instead of `q15_sat`, or a limit after the value has already wrapped |
| `block-deadline` alone: "changed after codec_done" | `codec_done` before the work |
| everything red, `stream-order` says "no delay of whole halves fits" | the halves are swapped |

A run of the starter ends after the host suite, so its baseline is `build` and `trusted-inputs`. A void run (exit 3) says nothing about the
solution; repeat it.
