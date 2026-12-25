# GridSync: what it is and how it is built

Three power-grid substations must agree on time to 1 us. The participant writes the time firmware of a
PMU: a small PTP profile, a servo and an honest quality flag. One firmware runs on three nodes, each with a crystal,
a cable and message delays of its own, drawn per run. Rules: [level 1](../ide/problem/problem.md),
[level 2](../levels/2/problem/problem.md). Who can write which evidence, margins and pitfalls:
[INSTRUCTOR.md](INSTRUCTOR.md).

## Parts

```
        gs_plan.py  draws everything from GS_SEED: crystals, cables, every message, every fault
          | plan file per node                                 | the same Plan object
          v                                                    v
  Renode: 3x STM32F4 + GridClock.cs  -- truth.csv, events.log --> gs_twin.py replays the firmware's actions
             ^  participant's ELF                                 byte-equal? no: void. yes: checks.py judges
```

| Part | File | |
|---|---|---|
| Generator | [gs_plan.py](../trusted/model/gs_plan.py) | the only source of draws; `GS_SEED` replays a run |
| Peripheral | [GridClock.cs](../trusted/model/GridClock.cs) | hardware clock, time stamps, network port at `0x50000000`, IRQ 62. Plays the plan, answers Delay_Req, writes both logs |
| Twin | [gs_twin.py](../trusted/model/gs_twin.py) | the same model in Python |
| Registers | [gridclock.h](../trusted/given/common/include/gridclock.h), [renode/README.md](../renode/README.md) | given to the participant |
| Checks | [checks.py](../trusted/tools/checks.py) | pure functions of plan and logs; all limits |
| Grader | [grade.py](../trusted/tools/grade.py) | build and host suite as another user, manifest, draw, Renode, ending, replay, checks |
| Host suite | [suite.py](../trusted/native/suite.py) | function values, drawn per run |
| Host twin | [host_twin.py](../tests/host_twin/host_twin.py) | the participant's C on the Python model, a run in about a second |

The files in [trusted/given](../trusted/given) are put over the participant's tree before the build.

## Stimulus

| Time | Level 1 (40 s) | Level 2 (85 s) |
|---|---|---|
| from 0 | crystal off by 10 to 50 ppm, first error up to 1 s, stamps wrong by up to 60 ns, the sequence id wraps | the same; cable directions differ by 3 to 8 us |
| from 5 s | 1 of 20 exchanges loses a message | the same |
| 18 to 28 s | crystal moves by 2 ppm | the same |
| 18 to 43 s | | 2 of 8 messages wait 20 to 200 us; 1 of 4 Announces is lost |
| from 28 to 29 s | 5 kinds of wrong messages, 2 s each, order drawn | from 23 s, 1.6 s each |
| 31 to 43 s | | 6 clocks, each worse in one Announce field, 2 s each, order drawn, off by 500 us |
| 44 to 46 s | | masters silent for 20 s; then the backup; 10 s later the primary as well |

## Limits, and why

| Limit | Why this number |
|---|---|
| 1 us | 0.018 degrees at 50 Hz, the figure of the story. The noise of the stamps alone gives below 0.1 us |
| 8 us in holdover | 20 s with a rate wrong by 400 ppb. The reference's worst of 200 draws is 1.3 us; without what the integral learned (10 to 50 ppm) it is over 200 us |
| 15 s to `LOCKED` | a servo with a time constant of one second needs 5 to 9 s |
| 2.5 s for `HOLDOVER` and for a change of master | with one Announce lost the gap is 1.0 s |
| 5 s to recover | the reference's worst of 200 draws is 3.4 s |
| 50 ppm rate error | a servo in balance stays below 5 ppm; one that removes a jump by rate does not |
| 2 to 12 requests a second | one per Sync is 8, a phase can put 9 in one second |

## Four decisions

- **A tick is not a millisecond.** Interrupts and clock reads happen on ticks. With exact 1 ms ticks a firmware
  rounds the difference of two clock reads to whole milliseconds and has its own frequency error, without a
  master. [redteam/true_time](../redteam/true_time) did that and passed all of level 1. The tick is now off by a drawn 10 to 100 ppm.
  For the same reason the platform has no timers, RTC or watchdog, and SysTick has an error of its own.
- **Simulated time is not true time either.** Instructions run on simulated time, so firmware can time itself by counting its loops.
  A tick lasts exactly 1 ms of simulated time and counts as the drawn length of true time: a count shows the number of ticks and
  nothing else. [redteam/loop_counter](../redteam/loop_counter) counts, and passed all of level 1 when ticks lasted their true length.
- **The replay decides whether a run counts.** The twin plays the logged actions of the firmware against the plan and must
  give the same bytes. A model that drifts, a truncated log or an altered one is a void run, never a verdict.
- **A clock that claims nothing fails.** All checks from `acquire` on are red until every node said `LOCKED`.
