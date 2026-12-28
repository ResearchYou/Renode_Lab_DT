# SteadyCut steps 2 and 3: what the twin showed against SPEC.md (mt04, 28 Dec)

One file for the reviewer: D1 to D7 as decided, the mt03 rows that still hold with their
numbers, and the rows of `docs/SPEC-DELTA-mt03.md` that moved in step 2. Nothing in the hub, the
SPEC or a limit was changed. Run ids are under `~/lab-runs/mt04/`.

## Decided (D1 to D7 of the task; they hold where the SPEC differs)

**D1.** The model is in the tree: `trusted/model/motor.py` and `trusted/model/test_motor.py`,
copied from the hub at commit `e18158fc`; `trusted/tools/hub.py` is removed and every tool and
test imports the tree's model. Changed for what mt03 measured, each commented in the file:
`LAT_OC_US` 5 -> 1 (measured, mt03-q3), `BOOT_US` 200 -> 64 (measured, mt03-q3), the 1 ms tick's
period 1000 -> 1000.27 us and its phase drawn per run from the seed by its own generator, uniform
over one tick (measured, mt03-plain-q2). No limit's number changed. `evaluate` changed only where
D3 says.

The tick's period: the smoke firmware's 1 ms `K_TIMER` is ten Zephyr ticks of
`CONFIG_SYS_CLOCK_TICKS_PER_SEC=10000` with `CONFIG_TICKLESS_KERNEL=y` and a 168 MHz STM32F4.
On the twin the 1 ms interrupt is ~1000.27 us (mt03 measured ~1000.12; the least-squares fit over
tick B lines of `mt03-plain-q2` l1s1 is 1000.268 and l1s2 1000.271, l2s1 1000.274):
`232120 B 3 0 2530 0` then `233121 B 3 0 1869 0` (1001 us) and `308136 B 3 0 2269 0` then
`309136 B 3 0 2280 0` (1000 us) in l2s1; `291131 B 6 0 9510 0` then `292132 B 6 0 9600 0`
(1001 us) and `300133 B 3 8139 0 0` then `301133 B 3 8219 0 0` (1000 us) in l1s1; a 1001 us
gap about every fourth tick over a run (mt03-plain-q2). The phase in the model is uniform in
[0, tick) from `seed * 7919 + level * 104729 + 12345`, so no other draw moves.

**D2.** `draw` has the two guarantees, read from the generated plan text and counted over 1000
seeds a level in `trusted/model/test_motor.py::test_the_draw_guarantees`: (i) two stop commands
whose times differ by 50 ms mod 100 ms (both levels); (ii) at level 2 one raise with a fixed
shape at the current limit: load 32 and a 1700 -> 4200 step (the drawn 1500..1700 / 3900..4200
raise is this one; the load step to 32 is 200 ms before the raise, so the shape is fixed). The
plan changes move every mt03 log flown against the old drawn plans: `mt03-q1`, `mt03-plain-q2`,
`mt03-switches`, `mt03-pollfix`, `mt03-bridgefix`, `mt03-q5cost` (its plain seeds 6..10 and the
seed-1 pairs) are superseded for plan-dependent claims; `mt03-q3` (`boot`, `oc`, `raw`) and the
memory runs (`mt03-mem`, `mt03-memplain`) use `gen_measure_plans.py`'s level 1 seed 1 motor line
and are unchanged.

**D3.** `idle`: load = instructions between the first and the last `LOAD` line over the capacity
of a never-idle processor (span x PerformanceInMips = 100), limit 0.50, weight 1. A complete run
without `LOAD` lines is void; an absent firmware event is a FAIL. `trusted/tools/judge.py` reads
it from the log beside `motor.evaluate`'s checks (as TurnKeeper's judge reads `load` and its
grade records `idle`). The model predicts it per row as a number: plain 0.020, a 200 us current
look 0.083, never sleeping 1.0 (measured, mt03-q5cost); the model writes `STAMP` and `LOAD` with
those numbers so its own `evaluate` returns `idle` too.

**D4.** `limit_every_10ms_same_step` and `bang_bang_law` sit on a limit: the study prints them
apart under "on a limit". A row whose verdict changes with the tick's phase is listed with the
phases and the check by `trusted/tools/phases.py`; nothing is tuned for it here.

**D5.** The references are written anew in the student's two files, for a reader; level 2 is
level 1 with the level 2 rules added. Typed lines by `pace.py` from each starter: level 1
`src/sc_pure.c` 43 + `src/steadycut.c` 96 = 139; level 2 (from level 1's reference plus stubs for
`sc_limit_step` and `sc_stalled`) `src/sc_pure.c` 14 + `src/steadycut.c` 51 = 65 (under 250,
level 2 at least 60; no ramp needed). The reference drives zero duty while stopped and the
bridge only through `sc.h`.

**D6.** Reference choices: commutation in the Hall edge's interrupt; speed from the time between
edges; the speed law every 1 ms with clamps and anti-windup against the duty and (level 2)
against the current limit (`out > limit_ceil` and `out < floor_duty` hold the integrator); the
current limit as the SPEC reference has it (a look every 1 ms, target 2800 mA, step
`(limit - mA)/20` per ms, ceiling = min(step, duty + 70)); kept from mt03's smoke limiter: its
2.8 A target, its `/20` per ms gain and its ceiling-plus-70 cap; dropped: the smoke's single
`limit_ceil`/`floor_d` handling in a 1 ms `look_work` loop replaced by the same arithmetic in the
reference's tick, with a `irq_lock` around the commutate write that keeps a tick from overwriting
a Hall edge's pattern (the mt03 smoke's `commutate()` took the lock; the first reference draft
did not and failed `commutation` at 993-994 us in `mt04-ref1`, fixed in the reference and every
alternative and wrong patch, reflown in `mt04-ref2`). Stall from edges that stop with
`sc_stalled`'s unsigned-subtraction guard; trips latched (`tripped`); restart on the next
nonzero command.

**D7.** Budgets and memory limits are not decided here; the measured processor seconds and peak
memory are in `docs/MEASUREMENTS.md`.

## mt03 rows that still hold

- Over-current line to handler: 1/1/3 us (most 7 of 192), not 5 (mt03-q3); `LAT_OC_US = 1`.
- Reset to the firmware's first wait: 64 us (`SC_MARK boot_wait_us 64 first_wake_us 1008`),
  not 200 (mt03-q3); `BOOT_US = 64`.
- Writes of 8 and 16 bits to TIM1/GPIOD are not seen by the model (mt03-q3 raw): the statement
  forbids participant code writing TIM1/GPIOD directly; the layer (`sc.h`) is the only bridge
  path; nothing is hooked.
- `idle` limit 0.50: plain smoke 0.0197..0.0202, currents read every 200 us 0.0827..0.0831,
  never-sleeping 1.0000 (mt03-parsed q5cost); memory grows about 6.5 MB a processor second,
  346 MB a virtual second never sleeping and 22.5 MB a virtual second sleeping.
- First risk (`mt03-q1`, old plans): smoke limiter 2.8 A `/20`: twin peak 5.116..5.932 A (margin
  from 34.1 %), worst 100 ms above rated 4.46..9.34 ms (margin from 53.3 %); the step 3 proof on
  the new plans is in `docs/MEASUREMENTS.md`.
- The 1 ms tick on the twin drifts (~1000.27 us here); a firmware that leaves the bridge on
  through a direction change answers up to 1 ms late (mt03-bridgefix); the reference stops with
  `sc_bridge_off` and zero duty.
- `bridge_on_after_stop` smoke switch keeps the bridge on with zero duty, failing `stop` only.

## What the study and the flights showed (numbers in `docs/MEASUREMENTS.md`)

- The two references pass 40 of 40 every check at each level; the smallest margin is 32.8 %
  (L2 `peak-current`, seed 50002, 6.051 A); no margin is under 25 %.
- D2's fixed raise at load 32, 1700 -> 4200 is not caught on every seed by `overshoot`: the study
  share of `antiwindup_duty_only` caught is 0.985 (base 50001, 200 seeds; also `over-current-time`
  0.025) and 0.990 (base 1, 100 seeds); it fails `overshoot` 0.985 / 0.990. Seeds 13 and 50020 are
  among those that pass it (overshoot 6.56 % and 7.82 %). The 50 ms pair makes
  `commands_read_every_100ms` fail `stop` on most seeds (0.855 / 0.900 caught L1, 0.975 / 0.950
  L2), still phase-dependent as D4 lists.
- `limit_on_the_line` passes 40 of 40 on the twin (worst `speed-band` 7.87 % at seed 9, margin
  21.3 %, under 25 %) and 40 of 40 in the model on those plans, but the model's base 1 study loses
  `speed-band` on seeds 21 (11.08 %) and 62 (11.66 %); `mt04-lol2` flew those two on the twin:
seed 21 fails `speed-band` 11.93 % on the twin too, seed 62 passes 9.75 % on the twin. So
`limit_on_the_line` is not accepted on every seed (no limit moved).
- `feed_forward_law` passes 20 of 20 at level 1 (worst `overshoot` 4.88 % at seed 8, margin
  39.0 %) and 40 of 40 at level 2 (worst `peak-current` 6.111 A at seed 15, margin 32.1 %).
- More rows change verdict with the tick phase than the three expected: the full list of
  `phases.py` (seeds 1..20, phases 0..800 us) is in `docs/MEASUREMENTS.md`.
- All Q4 wrong rows have the model's failed-check set on the twin at seeds 1 and 2; the
  never-sleeping row reaches 4.2 virtual s in 150 s, load 1.0000, peak 2.25 GB (pod 2.75 GB).
