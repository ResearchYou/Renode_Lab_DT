# ss02 prediction (written before the first pod: file mtime 31 Dec 2026 07:26:40 EET; first pod started 07:28:13)

## Step 2: timer-interrupt latency and jitter

Known twin facts (`spikes/timecage-probe/README.md`, `spikes/spindle-probe/README.md`): a pin
edge reaches a C# model at 1 us resolution after the CPU's `SyncTime`, two runs are byte-equal,
and a model's edge interrupt is served 3..14 us later (least/median/most 3/4/14 us).

Expected for TIM2's update interrupt toggling STEP on `stm32f4_disco` at 1900 steps/s on one
axis and at 3800 total (two axes): the handler start is late by about the same 3..15 us as the
spindle probe's edge interrupt, with a few tens of microseconds at most when both axes share
TIM2 (one update per step; a second axis's step is one handler entry later). Predicted latency
least/median/most 1/5/25 us; interval error relative to the programmed reload 0 us when the
latency is constant, and the jitter of the *difference* of two successive latencies ≤ ~20 us
least..most. Edges: every rising STEP edge logged once, no loss or doubling up to 3800 pulses/s;
ten virtual seconds at 3800 steps/s cost 40..120 wall s, 80..160 processor s and 0.8..1.2 GiB.

### The bound that would break the scenario

`stage.py`'s rotor (`Stage._check_step`) was evaluated with nominal `move_intervals` and one
interval shortened/lengthened (scratch script `~/lab-scratch/ss02/rotor_bound.py`,
`stage.py` unchanged):

| Where | nominal interval | violation when interval changes by |
|---|---:|---|
| first ramp step (`start` check, from ENABLE to first pulse) | 6180 us | shortened by > 239.0 us (interval < 5941 us) |
| second ramp step | 3820 us | shortened by > 388.6 us (`accel`) |
| ramp step 4 (index 3) | 2588 us | shortened by > 581.1 us (`accel`) |
| cruise at 1900 steps/s | 526 us | shortened by > 47.5 us (`speed`, v_mid > 2090 steps/s) |

Lengthening a single interval never tripped the rotor up to +600 us (the windowed acceleration
check absorbs it). A uniform shortening of all intervals fails `speed` above 10 % (2090/1900).
So the tight rule is **one step edge no more than 47 us early relative to the previous edge at
1900 steps/s** (and no more than 239 us early on the very first ramp step / 389 us on the
second). A correct firmware keeps the rotor's rule if the worst difference between successive
interrupt latencies stays under ~40 us; a first edge delayed by more than 0 us only helps the
`start` check. If the handler were late by more than 47 us *systematically on one edge and not
the next*, a correct firmware loses a step at cruise and the 1900 limit or the rotor tolerance
must change.

## Predicted failed checks of `stage.evaluate(stage.fly(plan, row))`, seeds 1..3

Computed on the host model before any flight (`stage.py` at the hub, read-only):

| Row | L | seed 1 | seed 2 | seed 3 |
|---|---:|---|---|---|
| `reference` | 1 | pass | pass | pass |
| `no_ramp` | 1 | position, reported, no-loss, deadline | same | same |
| `accel_30_too_steep` | 1 | position, reported, no-loss, deadline | same | same |
| `no_pause_on_reversal` | 1 | pause | pause | pause |
| `creeps_at_start_stop` | 1 | answers, deadline | answers, deadline | answers, deadline |
| `ramp_table` (accepted) | 1 | pass | pass | pass |
| `silent` | 1 | answers, position, reported, no-loss, enable, soft-limit, pause, deadline | same | same |
| `reference` | 2 | pass | pass | pass |
| `homes_on_first_bounce` | 2 | home | home | home |
| `axes_one_after_another` | 2 | deadline, home, path | same | same |
| `gentle_stop` | 2 | position, stop, slip | same | same |
| `ignores_slip` | 2 | answers, reported, slip | same | same |
| `ramp_table` (accepted) | 2 | pass | pass | pass |

`silent` passes only `run-completes` at both levels. The calibration of `judge.py` on the
`stage.fly` log must give `reference` pass at both levels seed 1 and `silent` failing every
check but `run-completes`.

## Assumed constants to be measured (SPEC section 9)

`REQ_US` 20, `ANSWER_US` 20, `GAP_US` 1000; plant loop cost; timer-interrupt latency and STEP
edge width; byte repeatability; cost of a 40 s run and of three 12 s timeouts.