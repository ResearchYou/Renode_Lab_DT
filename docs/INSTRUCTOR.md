# TimeCage: instructor notes (three levels)

## Running and judging

One evaluation builds the two student files, runs the host suite and flies two drawn seeds of 20 virtual s. A check
passes only when it passes in both. Replay one seed with `TC_SEED=<n>` (set outside the participant's files); the
seeds of an evaluation are in `results.json` under `run.seeds`. `TC_RUN_ANYWAY=1` flies after a red host suite and is
for mutant packs only. The report shows the firmware's console; `oven.log` is the evidence.

A **void** (exit 3) means the platform did not judge: wall limit, emulator crash, build stopped at 120 s, a missing
trusted event. Run it again. Only the processor budget (50, 50, 80 s a run) fails firmware by time. It is 3 times
the reference's worst (13.5, 13.6, 24.5 s), rounded up to 10 s, because processor seconds grow with the node's load.

## Levels

| level | points | typed lines | reference's worst processor s | budget s | evaluation wall s (reference, graded) |
|---|---:|---:|---:|---:|---:|
| 1 | 18 | 62 | 13.5 | 50 | 41 |
| 2 | 34 | 80 | 13.6 | 50 | 41 |
| 3 | 38 | 73 | 24.5 | 80 | 59 |

Typed lines are `factory/personas/pace.py`'s count from the level's starter to its reference. The three accepted
level 3 alternatives are 74, 112 and 93 lines from level 3's starter.

## The untouched starter

`scenario.yaml` declares `build`, `run-completes` and `trusted-inputs` as the baseline. A graded starter does **not**
pass exactly that:

| level | graded starter passes | why |
|---|---|---|
| 1, 2 | `build`, `trusted-inputs` (2 points) | the red host suite ends the evaluation before the run: `run-completes` is not run |
| 3 | `build`, `host-tests`, `trusted-inputs`, `analysis`, `run-completes` (7 points) | level 3 adds no pure function, so the host suite is green and the run is flown |

## Faults the grader catches

Each row flew through the image at seeds 1 and 2 and once graded (tc09c); named checks:

| level | fault | fails |
|---|---|---|
| 1 | priorities by period | `priority`, `deadline` |
| 1 | a relative sleep for one period | `release-latency`, `release-once`, `deadline`, `priority` |
| 1 | floor instead of ceiling in the response time | `host-tests`, `analysis` |
| 2 | no budget | `budget-cut` and what follows from an uncut overrun |
| 2 | no miss report | `miss-report` |
| 2 | overruns never trip the table | `mode-change` |
| 3 | limit two ticks early | `budget-cut` and most run checks |
| 3 | statistics read in a timer handler | every run check but `analysis` and `run-completes`, with the kernel's console line |
| 3 | thread created one release late | `release-once` and most run checks |
| all | a job that never returns to the scheduler | `run-completes`, by the flood of useless accesses (not by the budget), and every run check |

Only three faults a level have flown; the full matrices of SPEC section 6 have not.

## Caught on some plans only

`tick_charge_plus_one_tick` (ticks charged to the interrupted thread, one extra) is not an accepted design and is
caught by `budget-cut` only on some plans: 4 of 10 seeds on the twin (tc08-p5), 8 % of plans in the host model. The
model's share is not a student's odds.

## Known weaknesses

- `mode-return` has no positive condition: firmware that never changes the table passes it (the untouched level 2
  starter does).
- A level 1 solution at level 2 also fails `priority`: it sleeps until a tick that has passed when a release is late,
  which costs a tick each time.
