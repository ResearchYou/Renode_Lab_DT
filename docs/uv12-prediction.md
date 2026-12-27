# uv12 prediction: UndaVerde in three levels

Written before any uv12 pod and before any change to `trusted/model/corridor.py`. Read so far:
the uv11 report, its code and the uv11 logs (H1's cause below comes from
`uv11-faults-3`, `preempt_cuts_ped/l2-s1`).

## Level 2 run

- 65 virtual s. It is today's schedule with silence, fault and RESET 25 s earlier: silence
  35..37 s for 6..8 s, fault 56..57 s, RESET 4.0..4.5 s later, bad and foreign frames in
  14..43 s. The presses are today's (the last random one before 42 s).
- Needs: grid judged from 14 s; three MAIN starts per controller for `slew-limit` by 44 s;
  `drift_not_corrected` needs a judged start after 33.8 s (150 ppm over 5 ms); a served press
  at 42 s ends by 53.4 s; the post-RESET start-up takes 2 s of the 3.5 s left.
- A Renode run: 100 wall s, 106 processor s (uv11: 137 and 146 for 90 s).

## Typed lines (pace.py's rule; without comments beside it)

| step | with comments | without |
|---|---:|---:|
| level 1 to level 2 | 215 | 170 |
| level 2 to level 3 | 95 | 80 |

## Level 2 on the twin, worst of 20 seeds

| quantity | limit | twin |
|---|---|---:|
| corridor offset, ms | <= 5 | 1.6 |
| cycle length change, ms | <= 6 | 2.4 |
| green band / MAIN | >= 0.75 | 0.999 |
| offset in silence, ms | <= 5 | 1.4 |
| fault response, ms | <= 200 | 1.0 |
| flash period, ms | 50..200 | 98.8..101.2 |
| shortest green, ms | >= 1000 | 1500 |
| walk delay, cycles | <= 1.0 | 0.57 |
| yellow, all red off, ms | <= 15, <= 10 | 1.2 |

## Mutants

- To level 3: `plan_change_mid_green`, `preempt_cuts_ped`, `preempt_never_released`,
  `preempt_wrong_direction`.
- Level 2: the other twelve of today's level 2 and the new `fault_yellow_steady`.

## H1

`preemption` skips every lamp interval that ends at or before the PREEMPT time. The twin's
cut green ends in the same microsecond as the centre's log line (15030000, a quantum
boundary), the host model's 106 us after it. So the twin's cut green is not looked at, and the
commanded green 400 ms later counts as the response.

## The five faults of item 7 (seeds 1 and 2)

| patch | level | checks that fail |
|---|---|---|
| `drift_not_corrected` | 2 | `corridor-offset`, `holdover-silence`; maybe `slew-limit`, `green-wave` |
| `bad_crc_accepted` | 2 | `bus-filter` and several others (the accepted RESET restarts the head) |
| `fault_yellow_steady` | 2 | `fail-safe-flash` alone |
| `preempt_cuts_ped` | 3 | `pedestrian`, `min-green`; `preemption` at seed 1 only (group CROSS) |
| `plan_change_mid_green` | 3 | `plan-change`, `corridor-offset`, `green-wave` |
