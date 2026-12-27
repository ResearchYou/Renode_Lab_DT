# qt03: predictions, written before the first image build

Columns: build, host = `host-tests`, trust = `trusted-inputs`, ans = `answers`, dl = `answer-deadline`,
cnt = `pulse-count`, tv = `temp-value`, grid = `temp-grid`, idle = `idle-cost`, cost = `pulse-cost`,
chg = `period-change`, run = `run-completes`. P pass, F fail, - not run. Seeds 1 and 2 give the same row
unless said. "Forced" is `QT_RUN_ANYWAY=1`, "graded" is a participant's run. Run rows of the wrong
firmwares were computed with the host model (`meter.py`) for seeds 1 and 2; the image is not yet built.

## Level 1
| Firmware | build | host | trust | ans | dl | cnt | tv | grid | idle | run |
|---|---|---|---|---|---|---|---|---|---|---|
| reference, both ways | P | P | P | P | P | P | P | P | P | P |
| starter, graded | P | F | P | - | - | - | - | - | - | - |
| starter, forced | P | F | P | F | F | F | F | F | F | P |
| yield_poller, forced | P | P | P | F | F | F | F | F | F | P |
| relative_sleep | P | P | P | P | P | P | P | F | P | P |
| count_once_per_interrupt | P | P | P | P | P | F | P | P | P | P |
| nonce_ignored, forced | P | F | P | F | P | P | P | P | P | P |
| timer_restarted_relative | P | P | P | P | P | P | P | P | P | P |

## Level 2
| Firmware | build | host | trust | ans | dl | cnt | tv | grid | idle | cost | chg | run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reference, both ways | P | P | P | P | P | P | P | P | P | P | P | P |
| starter, graded | P | F | P | - | - | - | - | - | - | - | - | - |
| starter, forced | P | F | P | P | P | P | P | P | F | P | F | P |
| yield_poller, forced | P | P | P | F | F | F | F | F | F | F | F | P |
| tickless_not_enabled | P | P | P | P | P | P | P | P | F | P | P | P |
| work_grows_with_history | P | P | P | P | P | P | P | P | P | F | P | P |
| new_grid_from_command, seed 1 | P | P | P | P | P | P | P | F | P | P | F | P |
| new_grid_from_command, seed 2 | P | P | P | P | P | P | P | P | P | P | F | P |

So the graded untouched starter scores `build` and `trusted-inputs` at both levels, not `run-completes`: a red
host suite ends the evaluation before Renode (brief D4), and the stubs fail the suite. The brief expected
`run-completes` in the baseline; the measured value decides. The level 2 starter passes `pulse-cost` when forced:
it is the level 1 reference, whose pulses are read in the interrupt.

## Numbers
| Quantity | L1 | L2 |
|---|---:|---:|
| processor seconds of a reference run, most of 20 seeds | 13 | 10 |
| processor budget, s | 40 | 30 |
| wall of a graded evaluation, reference, s | 45 | 42 |
| wall of a forced evaluation, `yield_poller`, s | 42 | 42 |
| typed lines `app.c` / `meter_pure.c` / `app.conf` | 61 / 31 / 0 | 6 / 2 / 1 |
| image, size added over the base image, MB | 120 | 120 |

Both references' `peer.log` at seeds 1 and 2 equal qt02's byte for byte.

## Q1: inherited firmware (variants of the level 1 reference; level 1 plan / level 2 plan tickless)
| Trait | Level 1 | Level 2 | idle instr/s L1 / L2 | instr a pulse L2 | answer latency us |
|---|---|---|---|---:|---:|
| (a) thread waking every 5 ms | all pass | `idle-cost` and `period-change` fail | 400 000 / 150 000 | 300 | 25 |
| (b) semaphore a pulse, one take a wake | all pass | only `period-change` fails | 308 000 / 4 500 | 1 300 | 25 |
| (c) answer from work delayed one tick | all pass | only `period-change` fails | 308 000 / 4 500 | 300 | 800 |

## Added after the first rows (`qt03-rows-l1`), before the replacement row flew

`count_once_per_interrupt` passed every check at seed 1: predicted F in `pulse-count`, wrong. In qt02's
reference log of level 1 seed 1 all 239 pulses are read one at a time (`PRD n=1`): the interrupt reads
faster than the draw's close pairs (0.8 to 2.5 us) on the twin, where the model assumed 4.45 us. At
seed 2 one read returns 2 and the row fails (count 178, allowed 179). Its place in the level 1 rows is
taken by `pulses_read_on_request` (SPEC section 6, row 11). Predicted at seeds 1 and 2, forced and
graded-with-the-suite-green: every check passes but `pulse-count`, F.
