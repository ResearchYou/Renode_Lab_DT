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
| `hum-rejection` | `dac.s16`, the drawn frequency of the grid | As `stream-order` |
| `idle-noise` | `dac.s16` in the silences, and that the announcement was played | As `stream-order`. A silent cabinet fails |
| `loud-passage` | `dac.s16` against the exact output | As `stream-order` |
| `gain-ramp` | level 2: `dac.s16` and the drawn gains | As `stream-order`. The drawn gain reaches the firmware only through its register |
| `clock-loss` | level 2: `dac.s16`, and the codec's own lines on when the clock went and came | As `stream-order`. Without two losses in a running codec it fails |

**Checks whose evidence the participant can write: 0 of 11 at level 1, 0 of 13 at level 2.** What the firmware prints is shown and not read.

Left open, and no forgery: a participant can switch on the floating-point unit with assembler, or answer the host suite from
code that is right only there. The first still has to meet every requirement; the second fails in the run (`arm_*` in EXPECTED).

### Passing by luck

`redteam/l2_guesses_gain` is a correct solution but for the gain, which it guesses with the middle of every drawn range. `python3 tests/flown.py` flies it on the
host twin, every draw in full:

| Tree | Draws flown | Passed | Red most often |
|---|---|---|---|
| `l2_guesses_gain` | 1000 (seeds 10001 to 11000) | **0** | `gain-ramp` 1000, `filter-accuracy` 1000, `stream-order` 996, `loud-passage` 986, `clock-loss` 502 |

The other red-team trees leave out work that no draw makes unnecessary (`claims`, `aliased`, `l2_claims`: no filter, or no gain and no recovery), so they
were not flown 1000 times.

## Margins

Written by `python3 tests/margins.py` from the host twin, not from Renode. "Steps" are steps of the 16-bit output: -80 dBFS is an rms of 3.28 steps,
-45 dBFS one of 184. The time is the one Renode measured. Where each limit comes from is in SCENARIO.md, section 3.

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Margin |
|---|---|---|---|---|---|
| 1 | `stream-order` | error against the signal | < -10 dB | -67.7 | 577% |
| 1 | `block-deadline` | longest time to codec_done | < 8 ms | 3.14 | 61% |
| 1 | `filter-accuracy` | largest error | < 3.277 steps rms | 0.412 | 87% |
| 1 | `whine-rejection` | whine left | < 184.3 steps rms | 1.04 | 99% |
| 1 | `whine-rejection` | speech level off by | < 1 dB | 0 | 100% |
| 1 | `hum-rejection` | hum left | < 184.3 steps rms | 65.6 | 64% |
| 1 | `hum-rejection` | speech level off by | < 1 dB | 0.0179 | 98% |
| 1 | `idle-noise` | largest error | < 3.277 steps rms | 0 | 100% |
| 1 | `loud-passage` | largest error | < 3.277 steps rms | 0.336 | 90% |
| 2 | `stream-order` | error against the signal | < -10 dB | -57.2 | 472% |
| 2 | `block-deadline` | longest time to codec_done | < 8 ms | 3.74 | 53% |
| 2 | `filter-accuracy` | largest error | < 3.277 steps rms | 0.854 | 74% |
| 2 | `whine-rejection` | whine left | < 184.3 steps rms | 1.03 | 99% |
| 2 | `whine-rejection` | speech level off by | < 1 dB | 0.0001 | 100% |
| 2 | `hum-rejection` | hum left | < 184.3 steps rms | 112 | 39% |
| 2 | `hum-rejection` | speech level off by | < 1 dB | 0.0369 | 96% |
| 2 | `idle-noise` | largest error | < 3.277 steps rms | 0 | 100% |
| 2 | `loud-passage` | largest error | < 3.277 steps rms | 0.474 | 86% |
| 2 | `gain-ramp` | largest error in such a block | < 58.27 steps rms | 1.07 | 98% |
| 2 | `clock-loss` | error from 250 ms after the return | < 3.277 steps rms | 0.583 | 82% |
<!-- /margins -->

The error of a correct solution is its roundings: one of at most 0.5 steps in the low-pass filter and one in each notch (1 step each when it rounds down), and a
gain of 2 doubles them. What is left of the whine follows from
the coefficients: they attenuate 5 to 7 kHz by 70 dB or more. The hum that is left is the exact notch's own: it is 20 Hz wide,
and the grid is up to 0.2 Hz beside it. So the failure rate of a correct solution is 0 in every draw.

## What a solution takes

Typed lines from starter to reference, counted by `factory/bin/gate`: **level 1: 54, level 2: 40** (the rule allows 250).

Level 1 was 30 lines before the notch moved down from level 2 (SCENARIO.md, section 5). It is still short. Its difficulty is in seven decisions, not in typing: the
width of the sum, one rounding, the past, the half, the order of work and report, the format of the notch's coefficients, the format of its feedback. Level 2 is
shorter still and has three: the start of the ramp, one limit after the gain, who writes last into `tx` when the clock goes. No persona has tried either.

## Where people will get stuck (from the mutants; no session has run yet)

| They see | Cause |
|---|---|
| `filter-accuracy` -60 dBFS | each product is shifted instead of the sum |
| `filter-accuracy` about -26 dBFS, first wrong sample is 0 to 61 of a block | the past is lost at the edge of a block |
| red only in `loud-passage` | cast instead of `q15_sat`, or a limit between the filters |
| `hum-rejection` alone or with `filter-accuracy` | coefficients of the notch with 14 bits: it sits up to 2 Hz beside the hum |
| red only in `idle-noise` | the notch feeds back too few bits: with 8 it holds 5 steps for ever, with 10 it passes |
| level 2: red only in `clock-loss` | `tx` cleared in the interrupt while a half was in work; halves counted instead of read |
| level 2: red only in `gain-ramp` | the new gain from the first sample on, a shorter ramp, or one half too late |
| `block-deadline` alone: "changed after codec_done" | `codec_done` before the work |
| everything red, `stream-order` says "no delay of whole halves fits" | the halves are swapped |

A run of the starter ends after the host suite, so its baseline is `build` and `trusted-inputs`. A void run (exit 3) says nothing about the
solution; repeat it.

## Measured on labkit 1.9.0 (gv07)

The run script cuts the plan into 8 slices at the 100 us quantum; after each but the last the monitor writes the virtual
time and the instructions the cabinet has executed (`busy=("cabinet",)`). Those shares stand in the run record as
`renode_busy` and `renode_busy_last`, but **no busy limit is passed to `run_renode`**: polling `codec_status()` without
sleeping is a correct design in this scenario (`ok_polls_status: pass` at both levels), so it must not be stopped for a
high share. Without `busy_limit`, `completion.judge` skips its busy-share test and judges a processor-budget stop by the
half-plan rule with the pace marks: before half of the virtual time the run fails `run-completes`; at half or later it is
void ("the grading machine was probably busy: run it again"). A jump to an address with neither RAM nor flash is stopped
at once and fails `run-completes`, naming the address (labkit 1.8.0 and later).

The processor budget is **280 s** (`CPU_BUDGET_S` in [grade.py](../trusted/tools/grade.py)): three times the dearest
accepted design on this image (`poll_yield`, 90.104 s at level 2; 3 x = 270.3, up to the next 10 s). The wall limit is
500 s, above it. The reference has needed up to 11.711 s (level 1) and 13.443 s (level 2), and is busy 39.2 % / 47.1 % of
the time. Proof images `renode-lab/garavoce:k19-gv07-l1` (`sha256:2d5f2b1eb7627277876fd76a6c300e1cd5fe3dd720763088abe475fd5f7f29b6`)
and `k19-gv07-l2` (`sha256:07366b185352ec52c19fef18fd1f541d522d6e7a279cd6dca8fdb2aa09200708`); runs `gv07-proof-l1` and
`gv07-proof-l2`:

| Level | Row | Highest busy share | Processor s | Renode wall s | Verdict |
|---|---|---:|---:|---:|---|
| 1 | reference, seeds 201 to 204 | 39.20 % | 10.273 to 11.415 | 11.071 to 11.570 | pass, 11/11 |
| 1 | starter as shipped | - | - | - | fail `native-tests`, passes `build` and `trusted-inputs` |
| 1 | jump_to_nowhere, seed 201 | 39.20 % | 8.736 | 11.006 | fail `run-completes`, Renode exit 154, jumped to 0x60000000 at 4.5 of 12.02 s |
| 1 | ok_polls_status, seed 201 | 100 % | 52.530 | 56.597 | pass, 11/11 |
| 1 | poll_yield, seed 201 | 100 % | 79.655 | 85.514 | pass, 11/11 |
| 2 | reference, seeds 201 to 204 | 47.09 % | 12.094 to 12.702 | 12.590 to 13.006 | pass, 13/13 |
| 2 | starter as shipped | - | - | - | fail `native-tests`, passes `build` and `trusted-inputs` |
| 2 | jump_to_nowhere, seed 201 | 47.22 % | 8.457 | 10.820 | fail `run-completes`, Renode exit 154, jumped to 0x60000000 at 4.0 of 16.02 s |
| 2 | ok_polls_status, seed 201 | 100 % | 61.532 | 64.434 | pass, 13/13 |
| 2 | poll_yield, seed 201 | 100 % | 91.160 | 97.179 | pass, 13/13 |

The 4-seed measurement runs `gv07-meas-l1` and `gv07-meas-l2` gave the same shares: reference 10.854 to 11.711 s (L1)
and 12.265 to 13.443 s (L2); `ok_polls_status` 53.024 to 54.479 s (L1) and 62.508 to 63.900 s (L2); `poll_yield` 82.275 s
(L1) and 90.104 s (L2), all passing.

New rows of [EXPECTED](../tests/mutations/EXPECTED), both levels:

| Mutant | Failed checks | Note |
|---|---|---|
| jump_to_nowhere | `run-completes` | jumps to 0x60000001 after 6 s of virtual time and is stopped at once; the time in the report (4.0 or 4.5 s) is the last mark before it |
| ok_polls_status | none, pass | polls `codec_status()` without sleeping or yielding; busy 100 %, finishes inside the 280 s budget |
| poll_yield | none, pass | the same polling loop with `k_yield()`; busy 100 %, still finishes inside the 280 s budget (up to 91.2 s) |

The statement's row names the 280 s budget, the reference's and the polling design's measured use, the half-plan rule and
the jump sentence; it has no 60 % busy-limit sentence because no busy limit is set.
