# mt04 prediction (SteadyCut build steps 2 and 3), written before any change

Worktree `~/lab-wt/steadycut-scn`, head `7c40d9e0`. D1 to D7 of the task brief are taken as
decided. Every number below is a prediction, not a measurement.

## Q1: the references on 40 seeds a level

Both levels are expected to pass 40 of 40 runs every check, `idle` included (plain firmware load
about 0.020 against 0.50). Predicted twin worst values against the limits (model worst from the
SPEC "Margins" table in parentheses):

| Level, check | Limit | Predicted twin worst | Predicted margin | Model worst (old plans) |
|---|---:|---:|---:|---:|
| L1 `commutation` | 200 us | 10 us (Zephyr IRQ latency 3..11 us) | 95 % | 5 us |
| L1 `speed-band` | 10 % | 0.5 % | 95 % | 0.36 % |
| L1 `overshoot` | 8 % | 2.0 % | 75 % | 1.79 % |
| L1 `stop` | 20 000 us | 900 us (tick phase, now uniform) | 95.5 % | 200 us |
| L2 `commutation` | 200 us | 10 us | 95 % | 5 us |
| L2 `speed-band` | 10 % | 2.5 % | 75 % | 2.04 % |
| L2 `overshoot` | 8 % | 0.8 % | 90 % | 0.63 % |
| L2 `stop` | 20 000 us | 900 us | 95.5 % | 200 us |
| L2 `peak-current` | 9.0 A | 6.4 A | 28.9 % | 6.24 A |
| L2 `over-current-time` | 20 000 us | 10 500 us | 47.5 % | 9825 us |
| L2 `stall-trip` | 150 000 us | 60 200 us | 59.9 % | 60200 us |
| L2 `hall-trip` | 5 000 us | 5 us | 99.9 % | 5 us |
| L2 `restart` | 50 000 us | 900 us | 98.2 % | 200 us |

Smallest predicted margin: L2 `peak-current` about 28.9 % (margin under 34 %, above 25 %).
`idle` least about 0.0197, most about 0.0202. Same seed twice: `cmp` of `motor.log` equal at both
levels. The new guaranteed 1700 to 4200 raise at load 32 makes `antiwindup_duty_only` fail
`overshoot` on every seed, and the two stops 50 ms apart mod 100 ms make `commands_read_every_100ms`
fail `stop` on every seed.

## Q2: level 1's reference on a level 2 plan (seeds 1..5)

Predicted failed checks: `peak-current`, `over-current-time`, `stall-trip` on all 5 seeds (no
current limit and no stall trip at level 1). `hall-trip` and `restart` fail where the level 1
firmware turns the bridge back on at a valid Hall code after an invalid one; `restart` also fails
after the jam because the bridge is still on at the restart command. `speed-band` may fail after
the Hall fault if the rotor stops in an invalid sector and the bridge never comes on for the last
command. Predicted row: the same set is NOT guaranteed on every seed (differs in `hall-trip`,
`speed-band` or `restart` with the stuck line and rotor coast); all level 1 checks pass.

## Q3: the two near designs as C

`feed_forward_law`: expected to pass every seed at both levels; predicted worst at L1 `overshoot`
about 7.0 % (margin 12.5 %, seed near the model's worst 6.86 %), at L2 `peak-current` about 6.3 A
(margin 30 %). `limit_on_the_line`: expected to pass every seed at L2; predicted worst
`speed-band` about 7.8 % (margin 22 %, model 7.64 %, margin 23.6 %). A single seed crossing a limit
on the twin is a real risk for both. `speed_from_count_10ms`, `commutation_in_thread` and
`stall_by_current_and_speed` at seeds 1 and 2: pass every check, twin = model.

## Q4: wrong firmware as C, seeds 1 and 2

Predicted to have the same failed-check set as the model: all rows except `commands_read_every_100ms`
and `limit_of_one_sign`. `limit_of_one_sign` fails no check in the log at either seed (host suite
only). `commands_read_every_100ms` differs from the model on at least one seed in `no-start` and/or
`restart`: the model's tick phase is drawn from the seed and the twin's is its own (~944 us after
boot, period ~1000.27 us), so the poll boundary falls elsewhere; `stop` fails on both sides because
of the two stops 50 ms apart. `antiwindup_duty_only` fails `overshoot` on both seeds both sides
(the fixed raise); `no_restart` twin fails `speed-band` and `restart` (and `stop` per the model's
share), `trip_leaves_a_leg_on` fails `commutation`, `stall-trip`, `restart`; the never-sleeping row
at seed 1 reaches about 1.8 virtual s in 150 wall s, `idle` 1.000, fails `run-completes` and the
other checks of the idle row, peak memory about 1.4 GB.

## Q5: typed lines from each starter

Predicted (pace.py's typed-line count): level 1 `sc_pure.c` about 50 + `steadycut.c` about 100 =
about 150 (under 250); level 2 adds `sc_pure.c` about 20 + `steadycut.c` about 55 = about 75 (under
250, at least 60). If level 2 is under 60 on real C, report it and leave the ramp to the reviewer.

## Which rows change verdict with the tick's phase

Predicted: `commands_read_every_100ms` (`no-start`, `restart`; `stop` fixed by D2),
`limit_every_10ms_same_step` (`over-current-time` near the 20 ms line) and `bang_bang_law`
(`speed-band`, `overshoot` near the lines). Maybe also `limit_every_10ms` (`peak-current` /
`speed-band`) and the two near alternatives' margins, though their verdicts are predicted stable.