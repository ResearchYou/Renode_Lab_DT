# SteadyCut: notes for the instructor

## What each level is about

**Level 1** is six-step commutation from a Hall code, speed from the edge time between Hall
edges, a speed law with a duty clamp and anti-windup against that clamp, starting on command
and stopping when told. The usual failures: commuting on the tick instead of at the edge,
counting edges in a fixed window instead of timing the period, an integrator that winds up at
the duty clamp and overshoots, driving before the first command or leaving the bridge on after
a stop, or waiting in a busy loop and failing `idle`.

**Level 2** keeps level 1's turn and adds the electrical side: a phase-current limit of both
signs with anti-windup against the current ceiling and floor, a stall trip from edges that
stop, a Hall-fault trip from codes 0 and 7, a latched trip and a restart on the next nonzero
command. The usual failures: driving with the speed law's clipped duty instead of bounding the
duty from the measured current, looking at the current too rarely (or changing the bound too
fast when the look period changes), anti-windup only against the duty clamp, tripping on the
stall before the first edge at a start or not latching a trip, and an unsigned subtraction
that underflows when the Hall handler stamps an edge a microsecond after the tick read the
clock.

Level 2 starts from level 1's reference: the two new pure functions are stubs, so the level 2
starter passes the level 1 cases of the host suite and fails the new ones.

## A student asks: why does my level 1 solution fail the new level 2 checks?

Because level 2 adds a current limit, a jam and a Hall fault that level 1 never had. Without
the limiter the heavy start and the fixed raise pass the rated current; without the stall and
Hall trips the bridge stays on until the next command and `stall-trip`, `hall-trip` and
`restart` fail. A level 1 firmware does not fail a level 1 check on a level 2 plan in some
cases, but it fails the new checks; the statements list what each level judges.

## Free choices and accepted alternatives

Measured on the images and the host model (docs/MEASUREMENTS.md, SPEC section 6): a speed
from a count over 10 ms (`speed_from_count_10ms`), a feed-forward law (`feed_forward_law`) and
commutation in a thread the callback wakes (`commutation_in_thread`) are accepted at both
levels; at level 2 `stall_by_current_and_speed`, `limit_off_until_look` (a 200 us chopping look)
and `limit_every_200us` are accepted too. Every accepted alternative passes every check on
its flown seeds; `limit_off_until_look` is the costliest at 59.95 s (mt09-k19-l1/-l2).

On a limit, not accepted and not EXPECTED rows: `limit_on_the_line` (speed-band reaches
7.87 % on the twin at seed 9, 11.93 % at seed 21) and `bang_bang_law` (extra overshoot and
speed error). The third on-a-limit design, `limit_every_10ms_same_step` (its time above the
rated current sits on the 20 ms limit), is only a patch in `docs/on-a-limit/`, not a mutant in
`trusted/mutations/l2/`.

## Grading, budget and cost

Level 1 has 10 checks and 16 points; level 2 has 15 checks and 30 points. A check's weight
is in `docs/SCENARIO.md`. The grader flies one drawn seed per evaluation; `SC_SEED=<n>`
replays one. A red build or host suite stops the run before the simulation (the other checks
are not run). A void run (run again) comes from the platform or a missing trusted event.

The run is cut into ten slices; after each the script reads how much of the time so far the
processor was busy (labkit 1.10.0). Above **90 %** the run ends: `run-completes` fails with the
kit's sentence, `idle` fails with the share, the other checks are not run. The reference and
the accepted designs are at 1.9 to 2.4 % (level 1) and 1.9 to 5.7 % (level 2, the 200 us looks).
`idle` itself (at most half, over the whole run) is unchanged; the busy limit only ends early
what would fail it anyway. A jump to an address with neither RAM nor flash stops the run at
once and fails `run-completes`, naming the address.

The processor budget is **80 s** at level 1 and **180 s** at level 2: three times the dearest
accepted design on the labkit 1.9.0 image, up to the next 10 s (`commutation_in_thread`,
23.894 s -> 71.7 -> 80 s; `limit_off_until_look`, 59.954 s -> 179.9 -> 180 s). The reference
needed up to 23.777 s (level 1) and 30.277 s (level 2) over all mt09 reference runs; the
statements round these up to 25 s and 32 s. A run stopped at its processor budget fails
`run-completes` when no pace mark had been read (a `k_yield` loop), when the processor had been
busy for more than half of the time so far (then `idle` fails too), or when the slice that was open
had taken at least half of the budget and five times the dearest before it (a loop that began late,
for example one of resets); it is void otherwise.

| Level | Row | Busy share | Limit | Processor s | Wall s (Renode) |
|---|---|---:|---:|---:|---:|
| 1 | reference, seeds 1..4, both batches | 1.97 to 1.99 % | 90 % | 19.844 to 23.777 | 20.547 to 25.799 |
| 1 | `speed_from_count_10ms` (accepted, sleeps) | 1.98 % | 90 % | 21.486 to 23.722 | 21.620 to 25.077 |
| 1 | `commutation_in_thread` (accepted) | 2.39 % | 90 % | 22.347 to 23.894 | 22.944 to 25.181 |
| 1 | `jump_to_nowhere` | 2.10 % | 90 % | 10.436 to 12.138 | 12.586 to 15.344 |
| 1 | `never_sleeps` (spin) | 100 % | 90 % | 60.105 to 66.008 | 67.336 to 67.338 |
| 1 | `poll_yield` (`k_yield`) | 100 % | 90 % | 60.129 to 80.054 | 66.867 to 81.487 |
| 1 | `commutation_polled_1ms` (wrong, sleeps) | 1.80 % | 90 % | 18.408 to 19.678 | 18.716 to 21.374 |
| 2 | reference, seeds 1..4, both batches | 1.94 to 1.96 % | 90 % | 24.751 to 30.277 | 25.346 to 31.729 |
| 2 | `limit_every_200us` (accepted, sleeps) | 5.67 to 5.71 % | 90 % | 52.901 to 55.637 | 53.847 to 57.346 |
| 2 | `limit_off_until_look` (accepted, sleeps) | 5.51 to 5.55 % | 90 % | 48.998 to 59.954 | 49.780 to 62.291 |
| 2 | `jump_to_nowhere` | 2.19 % | 90 % | 10.735 to 12.532 | 12.881 to 14.816 |
| 2 | `never_sleeps` (spin) | 100 % | 90 % | 46.420 to 52.644 | 47.192 to 54.182 |
| 2 | `poll_yield` (`k_yield`) | 100 % | 90 % | 56.323 to 62.482 | 57.361 to 66.086 |
| 2 | `commutation_polled_1ms` (wrong, sleeps) | 1.77 % | 90 % | 21.885 to 23.381 | 22.238 to 24.554 |

The images of record are `mt10-l1` and `mt10-l2` (`a27a6d86`, labkit 1.10.0); their whole matrix agrees with this table
([MEASUREMENTS](MEASUREMENTS.md), last section). Values are over both mt09 proof batches (`mt09-k19-l1/-l2` with budgets 60/150 and the final
`mt09-k19b-l1/-l2` with 80/180); the final batch is the proof of record. `never_sleeps` stopped
with exit 155 (busy limit) at 1.6 s of 8.102 s at level 1 on the final image and at 1.1 s of
10.992 s at level 2; `poll_yield` stopped at exit 152 (the 80 s processor budget) after 1.6 s
at level 1 and exit 155 (busy limit) at 1.1 s at level 2. The starter as shipped fails only
`host-tests` (passed `build`, `trusted-inputs` = baseline); with `SC_RUN_ANYWAY=1` it fails the
same named checks with and without the busy limit (L1 `no-start,commutation,speed-band,stop,
overshoot`; L2 `stall-trip,hall-trip,restart,peak-current,over-current-time`) and is idle
(0.004 % busy L1, 2.04 % L2), so the limit does not turn them into "busy". All numbers:
[MEASUREMENTS](MEASUREMENTS.md).

`scenario.yaml`'s `estimated_minutes` (180 / 120 / 60 for novice / intermediate / expert) is
**proposed for people, not measured on people**.

## The persona rounds (`mt07-l1`, `mt07-l2`)

Six simulated students (language models with a written character) worked on each level of the
images `mt07`. They show where the statement is unclear, not how long a person needs.

| Level | Passed | Judged runs | Minutes | SUS | Hints taken |
|---|---:|---:|---:|---:|---:|
| 1 | 6 of 6 | 2 to 7 | 32 to 66 | 52.5 to 82.5 | 0 |
| 2 | 6 of 6 | 2 to 5 | 25 to 86 | 50 to 82.5 | 2 |

What stopped them, in the order to expect it in the lab:

- `commutation`: the tick writes a pattern from an old Hall code after the callback has written
  the new one. Ask who may preempt whom.
- `overshoot`: the integral grows while the duty is at its bound. Ask what the integral does
  while the motor accelerates.
- `peak-current` (level 2): a limiter called from the 1 ms tick is too slow for the current's
  rise. Ask how far the current climbs in one tick.

Seven of the twelve complained that the report gave "0 s" as the time of a failed check although
the statement promises the time; since mt10 every sentence has the time a reader finds in
`motor.log`.

## Known limits

- Rows on a limit have no EXPECTED row: `bang_bang_law`, `limit_on_the_line`
  (`motor.ON_A_LIMIT`); `limit_every_10ms_same_step` is only a patch in `docs/on-a-limit/`,
  not a mutant in `trusted/mutations/l2/`.
- Rows no run can see: `speed_law_in_handler` (`not-required`), `invalid_codes_driven` and
  `integrator_not_held` at level 1, `limit_of_one_sign` at level 2 (`host-only`).
- `antiwindup_duty_only` is written `always=overshoot`: the model fails it in all ten runs of
  seeds 1 and 2 (all five tick phases) and in both flights (mt06-m2, mt07-m2); the model
  catches it on 95 to 99 % of other draws.
- `stall_underflow` is not host-only: the clock reads from the Hall handler and the tick can
  be out of order by a microsecond and the unsigned difference wraps in a real run.
- `trusted-inputs` names no file count in its reason (mt05 decision 24): a count of the
  kernel tree tells a student nothing.
- The motor, its load and the plan are the lab's; no limit was moved for an alternative and
  no reference fails a check on the images of record.
