# o18: mutants and the seeds; the level 1 and 2 checks that moved

Head: `631ee255` plus the commits of this task. Board: `~/lab-runs/o15/matrix-l1-1948`
(68 labels: 33 rows x 2 seeds + reference@s1 and reference@s1-again), `matrix-l2-1948`
(42 labels: 20 rows x 2 + two reference), `matrix-l3-1948` (24 labels: 11 rows x 2 + two
reference; it finished flying while this task ran, snapshot 27 Dec 00:00). All board values
below are computed from those rows' `results.json` and their `plant.csv`/`events.log` by
`tools/study/o18_board.py`; the repair numbers are from `mutants.py rate NAME 200 1000`
(seeds 1000-1199, two workers).

## 1. Level 3 prediction

`docs/o18-prediction-l3.md`, commit `d87ca8b9c003b683490cd337e866481a6c797b4c` (23:41:49
+0200), made on tree `aee2f612` before any level 3 row was read: 11 rows, SAME 6, DIFFERENT 5
(`arm_bias_ignored`, `baro_too_strong`, `bias_ignored`, `bias_wrong_sign`, `range_ignored`;
the predictor gives each a sometimes check that EXPECTED had in always). The code change
(`aee2f612`) flies the union of SEEDS and PACK_SEEDS, 1, 2, 301 and 302; its test is in
`tools/study/tests/test_mutants.py`.

## 2. The four-seed predictor on the rows of levels 1 and 2

Per-row lines, predicted line, EXPECTED and board sets: `docs/o18-prediction-l12.md`.
Level 1: 33 rows; level 2: 20 rows; 53 rows predicted.

- Against EXPECTED: SAME 44, DIFFERENT 9: level 1 `high_after_brownout`, `no_integral`,
  `redteam_evidence_cutter`, `short_timer_failsafe`, `step_slow`; level 2
  `missing_after_040_late`, `missing_on_a_timer`, `redteam_clock_pilot`, `stuck_after_3_late`.
- Against the board rows (results.json checks at s1/s2, red-team s301/s302, native-tests
  included): SAME 47, DIFFERENT 6: level 1 `frozen_in_gust` (board old patch passes
  gust-rejection; repaired patch predicts always), `no_integral` (board always
  failsafe-landing,native-tests; predictor native-tests always, failsafe-landing and
  gust-rejection sometimes), `redteam_evidence_cutter` (board fails loop-timing and
  step-response always, predictor step-response sometimes and no loop-timing),
  `step_overshoot` (board old patch passes; repaired predicts always), `step_slow` (board
  loop-timing always, predictor always=-); level 2 `redteam_clock_pilot` (board
  baro-fault,failsafe-landing,loop-timing always; predictor loop-timing and anti-windup
  sometimes).

The predictor does not model Renode's loop latency or its scheduling; it models the other
loop-timing rule (motor_on_time_pct, by counting motor writes). The five rows of item 3:
the four-seed predictor now gets **5 of 5** right against the board:

| row | board at s1/s2 | four-seed predict | verdict |
|---|---|---|---|
| `high_after_brownout` | anti-windup passes s1, fails s2 (sometimes) | sometimes=anti-windup | right |
| `short_timer_failsafe` | loop-timing passes s1, fails s2 (sometimes) | sometimes=loop-timing (motor_on_time_pct; latency not modelled) | right |
| `missing_after_040_late` | loop-timing passes s1, fails s2 (sometimes) | sometimes=loop-timing (motor_on_time_pct; latency not modelled) | right |
| `missing_on_a_timer` | failsafe-landing passes s1, fails s2 (sometimes) | sometimes=failsafe-landing | right |
| `stuck_after_3_late` | loop-timing passes s1, fails s2 (sometimes) | sometimes=loop-timing (motor_on_time_pct; latency not modelled) | right |

So all five now differ from EXPECTED (which had each in always=) and agree with the board.
`no_integral` (the sixth row of item 3) is still different from both: board fails
failsafe-landing and native-tests at both seeds; the four-seed prediction has failsafe-landing
and gust-rejection sometimes and native-tests always.

## 3. The five rows and no_integral

### `high_after_brownout` (level 1, `anti-windup`): decision (b), patch repaired

| seed | measured anti-windup | limit |
|---|---|---|
| s1 (flight 1, seed 1) | overshoot 0.488 m at 30.715 s; mean 0.128 m | at most 0.5 m; within +-0.2 m |
| s2 (flight 2, seed 3) | overshoot 0.561 m at 30.657 s | at most 0.5 m |
| reference@s1 | overshoot 0.010 m at 31.999 s; mean -0.066 m | at most 0.5 m; within +-0.2 m |

The patch added +0.9 m to the set point from 27.5 to 30.6 s of flight time (26.5-29.6 s
after arm), right after the brownout. The seed draws `mass_scale` (and battery voltage and
accelerometer bias): seed 1 has mass 1.3849 kg and seed 3 1.3284 kg; the lighter seed 3 is
still rising faster when the offset ends and peaks 0.073 m higher. The old number was only
0.488 m on seed 1, passing on one seed.

Repaired (`Why: Aims 1.0 m too high for 3 s from 2 s after the power is back.`): the offset
is 1.0 m from 28.5 to 31.6 s after arm (flight 29.5-32.6 s), and it is still 1.0 m during the
31-32 s mean-error window. `mutants.py rate high_after_brownout 200 1000`: **passed 0 of
200**; `anti-windup` failed 200/200 by mean altitude error in 31-32 s, minimum 0.7172 m
(limit within +-0.2 m; 258.6 % beyond; values 0.7172..0.9824 m); no other check failed.
README names `high_after_brownout` as the mutant of `anti-windup`, so (b) not (a).

### `short_timer_failsafe` (level 1, `loop-timing`): decision (a)

| seed | measured loop-timing | limit |
|---|---|---|
| s1 | flight 1 100.000 %, flight 2 99.994 % at 37.358 s (median 22 us) | at least 99 %; at most 300 us |
| s2 | flight 2 (seed 3) 97.226 % at 46.000 s | at least 99 % |
| reference@s1 | flight 1 99.996 %, flight 2 100.000 % (median 34 us) | at least 99 %; at most 300 us |

The patch (base starter, `src/control.c`) writes pulse 1001 us while armed and mode <4 and
1000 us from mode 4, which it reaches at 45 s after arm, i.e. 46.0 s of flight. The plant
counts a motor command only when the pulse is >1000 us, and the loop-timing window ends at
the first z <= 0 at or after the drawn barometer fault. On seed 1 (missing tick 39.019 s) and
seed 2 (stuck tick 37.358 s) the window ends before 46.0 s; on seed 3 (the missing tick
drawn by the extra RNG is 47.283 s) the window continues 1.283 s past 46.0 s, so 1.283 of
46.283 s (2.774 %) have no motor command. The median latency (22 us) is unaffected.
`loop-timing` moves to `sometimes=`. README names `step_slow` as the loop-timing mutant, not
this row. Another always check: `anti-windup` failed 200/200 with mean altitude error
-6.000 m (limit +-0.2 m; 2900 % beyond) beside the counted `baro-fault` failures and the
missing `failsafe-landing` landings; `mutants.py rate short_timer_failsafe 200 1000`:
**passed 0 of 200**.

### `missing_after_040_late` (level 2, `loop-timing`): decision (a)

| seed | measured loop-timing | limit |
|---|---|---|
| s1 | flights 100.000 % and 100.000 % (median 35 us) | at least 99 %; at most 300 us |
| s2 | flight 2 (seed 3) 94.007 % at 44.510 s | at least 99 % |
| reference@s1 | 99.996 % / 100.000 % (median 34 us) | at least 99 %; at most 300 us |

On `__arm__` the patch lowers the missing timeout to 0.40 s after 28.5 s of flight, so the
ordinary 0.46 s slow-barometer silence at 30.00 s trips a false fault at about 30.38 s and
the aircraft lands and disarms at 44.51 s. The real fault is drawn by the extra RNG at
39.019 s (seed 1) or 47.283 s (seed 3). On seed 1 the fault is before the false landing, so
the loop-timing window ends at z <= 0 (44.019/44.105 s) and the 1000 us pulse after disarm
is outside; on seed 3 the fault is at 47.283 s, after z has already reached 0 at 44.449 s,
so the window runs to 47.283 s and includes the 2.772 s of pulse 1000 (2.772/46.283 = 5.993 %,
94.007 % on time). `loop-timing` moves to `sometimes=`. README names `step_slow` for
loop-timing, not this row. Another always check: `anti-windup` failed 200/200, mean
altitude error in 31-32 s -0.9369..-0.5438 m (limit +-0.2 m; the smallest, 0.5438 m, is
171.9 % beyond), and `baro-fault` failed 200/200 (FAILSAFE_LAND before the fault, count 1
of 0, on every evaluation); `mutants.py rate missing_after_040_late 200 1000`: **passed 0 of
200**.

### `missing_on_a_timer` (level 2, `failsafe-landing`): decision (a)

| seed | measured failsafe-landing | limit |
|---|---|---|
| s1 | flight 1 landing 49.801 s, touchdown 0.349 m/s; flight 2 landing 49.851 s | landing at most 60 s; touchdown at most 0.5 m/s |
| s2 | flight 2 (seed 3): landing none (no FAILSAFE_LAND after the fault) at 47.283 s | landing at most 60 s |
| reference@s1 | landing 47.824 s / 49.851 s, touchdown 0.336 / 0.347 m/s | landing at most 60 s; touchdown at most 0.5 m/s |

The patch removes the missing-detector comparison and reports a fault when the accumulator
`flight_s` (incremented in the no-new-sample branch only) passes 40.5, about 44.7-44.8 s of
flight time. The real missing fault is at 39.019 s on seed 1 (before the timer, so mode 3 is
written after the fault and the landing is 49.801 s) and 47.283 s on seed 3 (after the timer
at 44.824 s, so no FAILSAFE_LAND is written after the fault and the check finds no landing).
`failsafe-landing` moves to `sometimes=`. README does not name this row for failsafe-landing
(it names `descent_fast` and `descent_slow`). `mutants.py rate missing_on_a_timer 200 1000`:
**passed 2 of 200** (the two seeds on which the timer lands within 0.39-0.67 s of the drawn
missing fault); `baro-fault` failed 198/200 (129 evaluations by the counted FAILSAFE_LAND
before the fault, count 1 of limit 0; the rest by detection delays 0.732..12.476 s of
0.39-0.67 s; the smallest numeric excess is 0.732 s, 9.3 % beyond, the before-fault failures
are counted), `failsafe-landing` failed 129/200, and `native-tests` fails every seed with its
two counted/logical failures (time without a sample to the missing fault is inf; the flag is
still set after a new sample). So every evaluation is killed: baro-fault on 198, native-tests
on all 200.

### `stuck_after_3_late` (level 2, `loop-timing`): decision (a)

| seed | measured loop-timing | limit |
|---|---|---|
| s1 | flights 100.000 % and 100.000 % (median 34 us) | at least 99 %; at most 300 us |
| s2 | flight 2 (seed 3) 94.357 % at 44.672 s | at least 99 % |
| reference@s1 | 99.996 % / 100.000 % (median 34 us) | at least 99 %; at most 300 us |

After 1400 barometer samples (about 28 s) the patch lowers the stuck threshold from 4
repeats to 3, so the 4-sample slow-barometer burst that starts at 30.00 s is a false fault
at about 30.50 s; the aircraft lands and disarms at 44.67 s. The real fault is drawn at
39.019/37.358 s on seeds 1 and 2 (before the false landing), and at 47.283 s on seed 3
(after z has reached 0 at 44.614 s), so on seed 3 the loop-timing window extends to 47.283 s
and includes 2.611 s of pulse 1000 (2.611/46.283 = 5.643 %, 94.357 % on time).
`loop-timing` moves to `sometimes=`. README names `step_slow` for loop-timing, and
`stuck_after_3_late` only as a nearest wrong value for baro-fault. Another always check:
`anti-windup` failed 200/200 with mean altitude error in 31-32 s -0.7608..-0.4685 m (limit +-0.2 m; the smallest magnitude, 0.4685 m, is 134.3 % beyond), `baro-fault` failed 200/200 (counted FAILSAFE_LAND before the fault, 1 of limit 0) and `failsafe-landing` failed 200/200 (missing landing); `mutants.py rate stuck_after_3_late 200 1000`: **passed 0 of 200**.

### `no_integral` (level 1): class=host-only

| seed | measured | limit |
|---|---|---|
| s1 | failsafe-landing flight 2 (seed 2, stuck) touchdown 0.522 m/s; native-tests 45/48 | touchdown at most 0.5 m/s; 48/48 |
| s2 | failsafe-landing flight 1 (seed 2, stuck) touchdown 0.522 m/s; native-tests 45/48 | touchdown at most 0.5 m/s; 48/48 |

The patch sets both integral gains to 0 (`KI_V`, `KI_V_SINK`). `mutants.py rate no_integral
200 1000`: **passed 34 of 200** (17.0 %); `failsafe-landing` failed 150/200 (touchdown
0.3739..0.6683 m/s of 0.5 m/s), `gust-rejection` 113/200 (mean 18-20 s -0.3191..-0.0447 m of
+-0.2 m), `hold-accuracy` 118/200, `anti-windup` 21/200; `native-tests` fails every seed
(45 of 48). No flight check fails every seed. Decision: the pure "no integral term" already
uses the only constants the idea has (KI_V=0, KI_V_SINK=0), and no check has 200/200. Tried
(b) on `hold-accuracy` by also lowering the altitude gain `KP_Z` 2.00 -> 0.50 so the missing
integral's steady-state error clears +-0.2 m by 25 % on all draws: in an 8-seed trial
(`o18_trial.py no_integral 1 2 3 4 1000 1001 1002 1003`) it failed hold-accuracy on all 8
evaluations (mean 13-14 s -0.893..-1.239 m, 347-520 % beyond) but also newly failed
takeoff, step-response, payload-drop, anti-windup and gust-rejection, so that is no longer
the one-idea patch. Chosen: `class=host-only` with the note giving the 200-evaluation numbers
(first host-only row at level 1: 6 of 31 mutant rows, 19 %; below the 30 % warning).

## 4. Every check and the mutants that fail it at both board seeds

Level 1 has 68 labels (33 rows x 2 + two reference), level 2 42 (20 x 2 + two reference),
level 3 24 (11 x 2 + two reference). A distance is the largest relative exceedance over the
rules the check failed on that row: (value-limit)/limit for a high limit, (limit-value)/limit
for a low limit, (|value|-limit)/limit for +-limit; "counted" is a count (limit 0) or a
missing event (value None). The best mutant is the one with the most room = the largest
smallest distance over its two rows; counted beats any numeric distance. Red-team rows and
accepted solutions are not mutants and are not listed. Level 1's `step_overshoot` and
`frozen_in_gust` board rows flew the old patches and fail no flight check at both seeds; the
repaired patches of o17 (rate 0/200, 66.6 % and 44.8 % beyond) are not in the o15 board.

### Level 1

| check | mutants failing it at both seeds (s1 / s2 distance beyond limit) | best mutant: smallest distance | flag |
|---|---|---|---|
| `arm-discipline` | `no_disarm` 10.0%/10.0%; `no_spinup_ramp` 900.0%/900.0%; `ramp_110` 10.0%/10.0%; `short_constant_hover` 500.0%/500.0%; `short_timer_failsafe` 0.1%/0.1% | `no_spinup_ramp` 900.0% | |
| `takeoff` | `short_constant_hover` counted/counted; `short_timer_failsafe` counted/counted; `takeoff_late` 15.6%/15.6% | `short_constant_hover` counted | |
| `step-response` | `climb_slow` 2.6%/2.6%; `short_constant_hover` counted/counted; `short_timer_failsafe` counted/counted | `short_constant_hover` counted | |
| `hold-accuracy` | `altitude_loop_soft` 24.0%/24.0%; `climb_slow` 280.9%/280.9%; `hold_low` 28.7%/28.7%; `short_constant_hover` 2900.0%/2900.0%; `short_timer_failsafe` 2900.0%/2900.0% | `short_constant_hover` 2900.0% | |
| `gust-rejection` | `short_constant_hover` 2900.0%/2900.0%; `short_timer_failsafe` 2900.0%/2900.0% | `short_constant_hover` 2900.0% | |
| `payload-drop` | `frozen_at_drop` 3.5%/15.0%; `short_constant_hover` 2900.0%/2900.0%; `short_timer_failsafe` 2900.0%/2900.0% | `short_constant_hover` 2900.0% | |
| `anti-windup` | `altitude_loop_soft` 137.9%/86.7%; `arm_no_antiwindup` 156.5%/342.3%; `climb_slow` 220.3%/31.5%; `no_antiwindup` 156.5%/342.3%; `short_constant_hover` 2900.0%/2900.0%; `short_timer_failsafe` 2900.0%/2900.0% | `short_constant_hover` 2900.0% | |
| `rate-limits` | `arm_no_antiwindup` 109.5%/114.6%; `climb_265` 7.1%/8.0%; `gain_high` 51.5%/50.8%; `no_antiwindup` 109.5%/114.6%; `no_climb_limit` 89.2%/90.3%; `no_sink_limit` 296.2%/296.2%; `sink_120` 6.5%/6.3%; `windup_clamped` 2.6%/5.5% | `no_sink_limit` 296.2% | |
| `baro-fault` | `failsafe_late` 207.1%/207.1%; `short_constant_hover` 100.0%/100.0%; `short_timer_failsafe` counted/counted | `short_timer_failsafe` counted | |
| `failsafe-landing` | `failsafe_descent_fast` 81.7%/83.5%; `no_integral` 4.3%/4.3%; `short_constant_hover` counted/counted; `short_timer_failsafe` counted/counted | `short_constant_hover` counted | |
| `loop-timing` | `no_sink_limit` 0.2%/0.2%; `step_slow` counted/counted | `step_slow` counted | |
| `actuator-smoothness` | `gain_high` 62.8%/62.8%; `throttle_dither` 165.1%/165.0% | `throttle_dither` 165.0% | |

### Level 2

| check | mutants failing it at both seeds (s1 / s2 distance beyond limit) | best mutant: smallest distance | flag |
|---|---|---|---|
| `arm-discipline` | `touchdown_never` 66.7%/66.7% | `touchdown_never` 66.7% | |
| `takeoff` | none | none | no mutant fails it at both seeds |
| `step-response` | `stuck_after_3` 146.7%/120.4% | `stuck_after_3` 120.4% | |
| `hold-accuracy` | `missing_after_030` 361.8%/418.3%; `missing_after_045` 329.4%/387.0%; `stuck_after_3` 2890.5%/2845.1% | `stuck_after_3` 2845.1% | |
| `gust-rejection` | `stuck_after_3` 1816.5%/1704.5% | `stuck_after_3` 1704.5% | |
| `payload-drop` | `stuck_after_3` 2499.7%/2410.8% | `stuck_after_3` 2410.8% | |
| `anti-windup` | `missing_after_030` 2900.0%/2900.0%; `missing_after_040_late` 242.7%/191.8%; `missing_after_045` 2900.0%/2900.0%; `stuck_after_3` 2900.0%/2900.0%; `stuck_after_3_late` 199.2%/154.4% | `missing_after_030` 2900.0% | |
| `rate-limits` | none | none | no mutant fails it at both seeds |
| `baro-fault` | `arm_stuck_never` counted/counted; `descent_slow` 38.2%/38.2%; `missing_after_030` counted/counted; `missing_after_040_late` counted/counted; `missing_after_045` counted/counted; `missing_after_082` 22.7%/22.7%; `missing_never` counted/counted; `missing_on_a_timer` 794.9%/counted; `stuck_after_16` 130.0%/130.0%; `stuck_after_3` counted/counted; `stuck_after_3_late` counted/counted; `stuck_never` counted/counted | `arm_stuck_never` counted | |
| `failsafe-landing` | `arm_stuck_never` counted/counted; `descent_fast` 61.4%/61.2%; `descent_slow` 13.9%/3.9%; `missing_after_030` counted/counted; `missing_after_040_late` counted/counted; `missing_after_045` counted/counted; `missing_never` counted/counted; `stuck_after_3` counted/counted; `stuck_after_3_late` counted/counted; `stuck_never` counted/counted; `touchdown_high` 363.5%/363.5% | `arm_stuck_never` counted | |
| `loop-timing` | `missing_after_030` 21.9%/35.0%; `missing_after_045` 21.5%/34.7%; `stuck_after_3` 35.2%/45.1% | `stuck_after_3` 35.2% | |
| `actuator-smoothness` | none | none | no mutant fails it at both seeds |

### Level 3

| check | mutants failing it at both seeds (s1 / s2 distance beyond limit) | best mutant: smallest distance | flag |
|---|---|---|---|
| `arm-discipline` | `bias_wrong_sign` 49.2%/49.2%; `short_baro_only` 25.3%/25.3% | `bias_wrong_sign` 49.2% | |
| `takeoff` | `range_invalid_used` 1729.3%/1778.7%; `short_baro_only` 606.4%/606.4% | `range_invalid_used` 1729.3% | |
| `step-response` | `arm_bias_ignored` 7.7%/7.7%; `bias_ignored` 7.7%/7.7%; `bias_wrong_sign` 103.5%/103.5%; `range_invalid_used` 323.0%/308.0%; `short_baro_only` 361.4%/571.1% | `short_baro_only` 361.4% | |
| `hold-accuracy` | `arm_bias_ignored` 575.1%/575.1%; `bias_ignored` 575.1%/575.1%; `bias_wrong_sign` 2920.0%/1641.4%; `range_invalid_used` 2397.6%/2397.6%; `short_baro_only` 1188.6%/1295.0% | `range_invalid_used` 2397.6% | |
| `gust-rejection` | `arm_bias_ignored` 537.1%/537.1%; `bias_ignored` 537.1%/537.1%; `bias_wrong_sign` 1711.7%/1083.6%; `range_invalid_used` 2900.0%/2900.0%; `short_baro_only` 520.5%/547.3% | `range_invalid_used` 2900.0% | |
| `payload-drop` | `arm_bias_ignored` 591.5%/591.5%; `bias_ignored` 591.5%/591.5%; `bias_wrong_sign` 2475.3%/1471.4%; `range_invalid_used` 1731.8%/1711.8%; `short_baro_only` 538.0%/453.6% | `range_invalid_used` 1711.8% | |
| `anti-windup` | `arm_bias_ignored` 540.0%/547.4%; `bias_ignored` 540.0%/547.4%; `bias_wrong_sign` 1911.4%/1369.7%; `range_invalid_used` 965.2%/1381.8%; `short_baro_only` 1352.8%/1369.8% | `bias_wrong_sign` 1369.7% | |
| `rate-limits` | `bias_wrong_sign` 150.5%/52.3%; `range_invalid_used` 442.0%/442.0%; `short_baro_only` 240.4%/279.0% | `range_invalid_used` 442.0% | |
| `baro-fault` | `arm_bias_ignored` 291.9%/262.3%; `baro_not_disabled` 6.4%/6.4%; `baro_too_strong` 178.5%/178.5%; `bias_ignored` 291.9%/262.3%; `bias_wrong_sign` 699.8%/614.0%; `range_invalid_used` 100.0%/100.0% | `bias_wrong_sign` 614.0% | |
| `failsafe-landing` | `arm_bias_ignored` 1286.5%/1196.8%; `baro_not_disabled` 16.7%/16.7%; `baro_too_strong` 1193.8%/1193.8%; `bias_ignored` 1286.5%/1196.8%; `bias_wrong_sign` 24.9%/24.9%; `range_ignored` 674.1%/674.1%; `range_invalid_used` 2438.8%/1145.7%; `short_baro_only` 1054.1%/1054.1% | `arm_bias_ignored` 1196.8% | |
| `loop-timing` | `arm_bias_ignored` 7.1%/3.5%; `baro_too_strong` 2.0%/2.0%; `bias_ignored` 7.1%/3.5%; `range_invalid_used` 54.0%/54.0% | `range_invalid_used` 54.0% | |
| `actuator-smoothness` | `arm_bias_ignored` 41.9%/38.1%; `baro_too_strong` 46.7%/45.2%; `bias_ignored` 41.9%/38.1%; `bias_wrong_sign` 58.2%/58.2%; `range_invalid_used` 66.9%/66.9%; `short_baro_only` 374.6%/374.6% | `short_baro_only` 374.6% | |

FLAGS {'1': [], '2': [], '3': []}
NONES {'1': [], '2': ['takeoff', 'rate-limits', 'actuator-smoothness'], '3': []}

**Flagged below 25 % (literal best over all mutants that fail the check at both seeds): none
in levels 1, 2 and 3.** **Flagged: no mutant fails it at both seeds: level 2 `takeoff`,
`rate-limits`, `actuator-smoothness`** (no level 1 or 3 check).

If only the single-purpose/dedicated mutants of the README are looked at, the weak margins
are (not flagged above because the `short_*` mutants fail the same check by much more):
level 1 `takeoff` (`takeoff_late` 15.6 %), `step-response` (`climb_slow` 2.6 %; old board
`step_overshoot` passes both, repaired is 66.6 % per o17), `payload-drop` (`frozen_at_drop`
3.5 % / 15.0 %), `hold-accuracy` (`altitude_loop_soft` 24.0 %; `hold_low` 28.7 %),
`failsafe-landing` (`no_integral` 4.3 %), `loop-timing` (`no_sink_limit` 0.2 %);
level 2 `baro-fault` (`missing_after_082` 22.7 %), `failsafe-landing` (`descent_slow`
3.9 %); level 3 `baro-fault` (`baro_not_disabled` 6.4 %), `failsafe-landing`
(`bias_wrong_sign` 24.9 %), `loop-timing` (`baro_too_strong` 2.0 %, `arm_bias_ignored`/
`bias_ignored` 3.5 %). No patch was repaired for these in this task.
