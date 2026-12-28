# mt05 prediction (SteadyCut build step 4, first half), written before any change

Worktree `~/lab-wt/steadycut-scn`, head `0a268f69`. D1 to D7 of the task brief are taken as
decided. Every number below is a prediction, not a measurement.

## D1: the stop pair and the virtual time it adds

`draw` will keep the first stop where it is and remove the vacuous second stop 50 ms later. The
last nonzero command keeps its drawn time; its running stretch ends with a stop `t2` at the first
grid point of `t1 + 50 ms mod 100 ms` no earlier than 1000 ms after that command (the stretch is
1000 to 1100 ms, above the 700 ms floor), and the plan ends 50 ms later, when `stop`'s window
has closed. No new random draw is needed and the RNG order before the final command is unchanged,
so no other drawn value or time moves for a seed.

Virtual time added: the old plan ended 1100 ms after the last command. The new end is
`t2 + 50 ms` with `t2` uniform over the 100 ms grid in `[last + 1000, last + 1100)`, so the plan
end moves by -50 to +50 ms (mean 0): the trailing 50 ms after `t2` is the window added by the
stop check, and the last running stretch is about 50 to 150 ms shorter than before. Plan length
stays about 8.0 s at level 1 and 11.3 s at level 2.

The `test_the_draw_guarantees` least counts over 1000 plan texts a level: level 1
`{stops 2, raised 3, speeds 3, loads 3}`, level 2
`{stops 2, raised 3, speeds 4, loads 5, jam 1, hall 1, restart_cmds 3, fixed_raise 1}`, each
stop ending a stretch with a nonzero command at least 700 ms before it and the two stops 50 ms
apart modulo 100 ms. No other count moves.

## Q1: the references on 40 seeds a level on the image

Both references are predicted to pass 40 of 40 runs every check at both levels. Twin worsts are
predicted to be about those of mt04 (the new final stop adds a second stop sample, so `stop` can
be as late as one tick, up to about 1000 us, still 95 % inside 20 000 us):

| Level, check | Limit | Predicted twin worst | Predicted margin | Predicted model worst |
|---|---:|---:|---:|---:|
| L1 `commutation` | 200 us | 25 us | 87.5 % | 5 us |
| L1 `speed-band` | 10 % | 2.5 % | 75 % | 0.3 % |
| L1 `overshoot` | 8 % | 3.9 % | 51 % | 1.2 % |
| L1 `stop` | 20 000 us | 950 us | 95.3 % | 980 us |
| L1 `idle` | 0.50 | 0.0204 | 95.9 % | 0.020 |
| L2 `commutation` | 200 us | 25 us | 87.5 % | 5 us |
| L2 `speed-band` | 10 % | 1.3 % | 87 % | 1.2 % |
| L2 `overshoot` | 8 % | 0.7 % | 91 % | 0.4 % |
| L2 `stop` | 20 000 us | 980 us | 95.1 % | 980 us |
| L2 `peak-current` | 9.0 A | 6.1 A | 32 % | 5.95 A |
| L2 `over-current-time` | 20 000 us | 8 800 us | 56 % | 8 700 us |
| L2 `stall-trip` | 150 000 us | 60 300 us | 59.8 % | 61 000 us |
| L2 `hall-trip` | 5 000 us | 5 us | 99.9 % | 5 us |
| L2 `restart` | 50 000 us | 1 000 us | 98 % | 990 us |

Smallest predicted margin: L2 `peak-current`, about 32 % (6.1 A, above 25 %). The pair's
`motor.log` is predicted byte-equal at both levels. Cost of one evaluation on the image is
predicted near mt04's (the plan is about 0.1 s shorter): least / median / most about L1 30 / 34 /
38 processor s, 16 / 19 / 20 wall s, 0.85 / 0.87 / 0.92 GiB peak; L2 40 / 42 / 46 processor s,
21 / 22 / 24 wall s, 0.91 / 0.93 / 0.98 GiB peak.

## Q2: the untouched starters, as graded

At both levels four drawn graded starter rows are predicted to pass `build` and `trusted-inputs`
and fail `host-tests` (the stubs fail the host suite), with no run flown. Predicted score of the
total: level 1 **2 / 16** (build 1, trusted-inputs 1), level 2 **2 / 30**; the rest of the
checks is not run. `run-completes` is not reached (the red host suite ends the run there), so
the starter's baseline is `[build, trusted-inputs]` at both levels.

## Q3: `commands_read_every_100ms`, level 1

On the twin, seeds 1 to 20 with `SC_RUN_ANYWAY=1`: predicted caught by `stop` on **every seed**
20 of 20, because each of the two stops now ends a running stretch and the 100 ms poll is
50 ms out of phase with the other stop; the late stop is the one whose command falls further
from the poll boundary, by at least about 50 ms and up to about 100 ms (one stop is 20 ms or
more late when the other is 50 ms or more late). In the model, seeds 1 to 300 and 50001 to
50200 with the five phases 0, 200, 400, 600, 800 us: predicted caught by `stop` on every seed
and every phase (4000 of 4000).

## Q4: the never-sleeping row under the budget, seed 1, twice

Budget placeholders three times the mt04 reference cost: 115 processor seconds at level 1 and
140 at level 2 (rounded up to a multiple of 5). The level 1 never-sleeping row spends about
78 processor seconds a virtual second on the twin (mt04: 4.2 virtual s in 280 processor s), so
at the level 1 budget it is predicted to stop near **1.5 virtual s of about 8.0 s** (under half
the plan) at about **1.1 to 1.2 GiB** peak. Both runs are predicted **FAIL, not VOID**:
`run-completes` fails (stopped at the budget before half the plan), `idle` fails with load
1.000, the other run checks are not run. The graded result says the simulation was stopped at
its processor budget at about 1.5 s of 8.0 s, the firmware never sleeps.

## D2: four other shapes of the level 2 fixed raise

Tried in the model (load 32 is the heaviest drawn load; the shapes vary the two speeds):

| Shape | load (mN m) | from rpm | to rpm | Predicted |
|---|---:|---:|---:|---|
| S1 | 32 | 1700 | 4400 | not taken: `antiwindup_duty_only` least overshoot about 8 to 9 %, under 10 % |
| S2 | 32 | 1700 | 4600 | taken: least overshoot about 11 to 13 %; reference stays above 25 % on overshoot, peak-current and speed-band |
| S3 | 32 | 1400 | 4200 | not taken: least overshoot about 9 to 10 %, near the 10 % line |
| S4 | 32 | 1400 | 4600 | taken: least overshoot about 12 to 14 %; reference and alternatives keep their margins |

If none meets all three conditions (overshoot of 10 % or more, reference margin 25 % or more on
every check, no accepted alternative failing a seed), the raise stays at load 32, 1700 -> 4200
and `antiwindup_duty_only` get the row `sometimes=overshoot`. No limit and no weight moves.