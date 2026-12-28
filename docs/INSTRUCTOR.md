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
its flown seeds; `limit_every_200us` is the costliest at 50.57 s.

On a limit, not accepted and not EXPECTED rows: `limit_on_the_line` (speed-band reaches
7.87 % on the twin at seed 9, 11.93 % at seed 21) and `bang_bang_law` (extra overshoot and
speed error). The third on-a-limit design, `limit_every_10ms_same_step` (its time above the
rated current sits on the 20 ms limit), is only a patch in `docs/on-a-limit/`, not a mutant in
`trusted/mutations/l2/`.

## Grading, budget and cost

Level 1 has 10 checks and 16 points; level 2 has 15 checks and 30 points. A check's weight
is in `docs/SCENARIO.md`. The grader flies one drawn seed per evaluation; `SC_SEED=<n>`
replays one. A red build or host suite stops the run before the simulation (the other checks
are not run). A void run (run again) comes from the platform or a missing trusted event; a
run stopped at its processor budget fails when it had come less than half of its plan and is
void past half, unless `idle` fails on it, in which case it fails. The budget is 95 processor
seconds at level 1 and 155 at level 2: level 2's is 3.07 times the costliest accepted firmware
(`limit_every_200us`, 50.57 s) and 6.9 times the reference's most (22.515 s); level 1's is
3.04 times the reference's most (31.234 s). One evaluation costs about 43 s wall at level 1
and 50 s at level 2 on a free node (estimate from mt02-p3a; measured on mt06-b2 a level 2
reference took 37.0 s wall, 20.13 processor s of Renode and 778 MiB peak).

`scenario.yaml`'s `estimated_minutes` (180 / 120 / 60 for novice / intermediate / expert) is
**proposed, not measured**: no persona round has been run on SteadyCut yet.

## What the persona rounds have NOT been asked yet

There has been no persona session on SteadyCut (mt07 is the first point at which the
statements, hints and images of record exist). The rounds should ask:

- whether the statements' requirement tables and worked examples are enough to get a level 1
  solution without taking the hint ladder, and where the hint ladder is too specific;
- which free design (edge or thread commutation, period or count speed, duty-bound or
  chopping limiter, stall from edges or from edges and current) each persona chooses and where
  they get stuck;
- whether a form like `antiwindup_duty_only` (overshoot over 8 % on every seed and tick
  phase of the model and both flights; the model catches it on 95 to 99 % of other draws) is
  met on the drawn seeds a persona sees;
- whether the level 2 Hall-clock sentence is noticed and what the student does about it;
- whether the 2-hour lab and the shorter hackathon slot match `estimated_minutes`.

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