# Why a longer quantum loses lamp lines (uv05, written before any uv05 run)

Source: the pods on disk, `uv04-cost1` and `uv04-cost2` (`~/lab-runs/uv04/`). The five logs of
B0, Q1 and Q5 are byte-equal between the two pods.

## What differs

Lines per controller (c0, c1, c2, c3):

| Config | quantum | lamp lines | lines not on the quantum grid |
|---|---:|---|---|
| B0 | 100 us | 746, 744, 746, 744 | 0, 0, 0, 730 |
| Q1 | 1 ms | 414, 414, 414, 744 | 0, 0, 0, 736 |
| Q5 | 5 ms | 150, 150, 150, 744 | 0, 0, 0, 736 |

- First difference of controller 0, Q1 against B0 (and Q5 against B0): line 9, virtual time
  200 000 us. B0 has `200000 MAIN_R 0`; Q1 has no edge there (its next is `400000 MAIN_R 0`).
- Only the timer-driven lamps lose lines. `MAIN_R` (100 ms heartbeat): 600, 299, 59.
  `PED_R` (1 s): 60, 29, 5. `PED_G` (one toggle per received frame): 81 for every controller
  at every quantum. `bus.log` is identical.
- In Q1 and Q5, `lamps0.log`, `lamps1.log` and `lamps2.log` are the same file, although the
  three clocks are set to +180, -220 and +270 ppm. `lamps3.log` is the same at all three
  quanta and keeps its drift (`200063`, `300092`, ... us).

## Hypothesis

On controllers 0 to 2 the SysTick interrupt is delivered only at quantum boundaries, at most
once per boundary. With a 500 us tick (2000 Hz) and a quantum of 1 ms or 5 ms, only one of 2 or
10 expiries reaches Zephyr, so its uptime runs at 1/2 or 1/10 speed. The heartbeat is 200 ticks:
200 x 1 ms = 200 ms and 200 x 5 ms = 1 s, which are the observed periods (`PED_R`: 2 s, 10 s).
At 100 us no tick is lost, but c0 to c2 are already late by up to one quantum (all their lines
are on the 100 us grid; c3's are not). Controller 3 is spared for a reason these logs do not
give; it is the last machine in the script. Whether that is its position or something of its
own is open.

## Suspects and their state

| Suspect | State from the logs |
|---|---|
| UART bytes delivered at quantum boundaries and lost by the receiver | refuted: 80 `PED_G` toggles for 80 frames on every controller at every quantum |
| Late broadcast rejected as stale | refuted: the smoke firmware has no such check (`src/main.c`, `bus_isr`) |
| The C# centre's timer granularity | refuted: `bus.log` is byte-equal at the three quanta |
| A timeout in the control loop | it is the tick itself: see hypothesis |

## What would refute it

Print `k_uptime_get()`, the cycle counter and frame counters once a second. The hypothesis is
wrong if c0's uptime keeps virtual time at 1 ms. To find why c3 differs: create the machines in
reverse order (position against identity), add an idle fifth machine last, and switch off
`SetGlobalSerialExecution` or `SetGlobalAdvanceImmediately`.

## The build switches (brief item 2)

The brief says T1, TL, L10 and ALL did not build. The logs say otherwise: in `uv04-cost1`
the build wrapper failed before compiling (`run_cluster.sh: line 104:
/workspace/output/build_/tmp/uv_build/ctl_t1.log: No such file or directory`; fixed by
`c096b94c`). In `uv04-cost2` all five printed `BUILD_OK`, then `RENODE label=cost_T1
rc=skip_build_failed`: `build_cfg` passed `-d "$BUILD/$dir"` with `dir` already under `$BUILD`,
so the ELF went to `/tmp/uv_build/tmp/uv_build/ctl_t1/` and the run step did not find it.
