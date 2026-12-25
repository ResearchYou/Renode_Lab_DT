# cs06: prediction, written before any number was changed or measured (25 Dec, start 23:57)

Reasoning only (no run of budget.py or flight.py yet in cs06). Numbers for "today" are cs05's.

## The hypothesis: capacity 13.8 to 15.0 Wh (times 1.5)

It gives every load the charge rate per bench second of 100:1, but sun and eclipse stay 1.5 times
shorter than at 100:1. The first eclipse ends at 8 to 10 bench s in both, so M2 and M3 come back.
M1 should NOT: from the end of eclipse 1 the battery has one sun of 23.8 s before eclipse 2, and in
it now gains two thirds of the points (the eclipse takes two thirds too, but the gain is the larger
number). I expect the hypothesis to fail on M1.

| | predicted for capacity x1.5 | today (cs05) |
|---|---|---|
| reference, worst R11 over 1000 seeds | 48.3 % (47.5 to 49.5), some tens of seeds fail | 49.82 % |
| reference, worst R12 | 45 % of best (30 to 60): below 50 % possible | 53.3 % (600 seeds) |
| 39.5 % reported for at least | 0.57 s | 0.38 s |
| first eclipse's bottom | 35.7 % (35.4 to 36.0) | 34.99 % |
| trip_at_39 fails R7 | 1000 of 1000 | 92 of 100 |

What it would break:
- payload_whenever_sun and planner_no_eclipse still under the floor on every seed (an eclipse takes
  12.5 points: from 55 % that ends at 43 %). payload_never still fails R12.
- R12's choice gets small: the worst draws (weak array, large battery) have little or no payload
  before sun 2, some under the 3.0 s of payload that the latch-up needs (R14 then has no latch-up).
- command set A still fits before 54.5 % (charging is slower), but 55.0 % comes so late on the worst
  draws that NOMINAL is not reached before eclipse 2.

## My alternative: the heater, 1.20 W to 0.60 W (capacity unchanged)

The heater is on in eclipse only. A smaller one slows the drain in both eclipses (M2, M3, M1) and
leaves the sun alone, so the first sun gains what it does today.

| | predicted for heater 0.60 W |
|---|---|
| reference, worst R11 over 1000 seeds | 54.0 % (53 to 56) |
| reference, worst R12 | 58 % of best (50 to 68) |
| 39.5 % reported for at least | 0.48 s |
| first eclipse's bottom | 35.4 % (34.8 to 36.0) |
| trip_at_39 fails R7 | 1000 of 1000, with little to spare |

What it might break: an eclipse in NOMINAL takes 14 to 15 points instead of 18 to 19;
payload_whenever_sun still under the floor on every seed, planner_no_eclipse (55 %) too (to about
40 %); payload_never still fails R12; command set A still fits before 54.5 %. R12 keeps a real
choice (best over worst allowed schedule about as today).

## Measured (added after the work; nothing above was edited)

Offline: `budget.py` at 150:1, 2000 draws. Native: `flight.py` at level 2 (`docs/cs06-budget-table.md`).

| capacity x1.5 | predicted | measured |
|---|---|---|
| reference, worst R11 | 48.3 % (1000 seeds) | 49.11 % native (100 seeds, 13 fail); offline predictive(4) 48.41 % |
| reference, worst R12 | 45 % of best | 34.3 % native (100 seeds); offline worst share 0 |
| 39.5 % reported for at least | 0.57 s | 0.50 s (offline, in 0.1 s steps) |
| first eclipse's bottom | 35.7 % | 35.72 % offline |
| payload_whenever_sun, planner_no_eclipse under the floor | on every seed | 200 and **196** of 200 |
| command set A before 54.5 % | fits | fits, 1000 of 1000 |

| heater 0.6 W (predicted), 0.5 W (flown in full) | predicted (0.6) | measured 0.6 | measured 0.5 |
|---|---|---|---|
| reference, worst R11 | 54.0 % | offline 50.32 % | 52.20 % native, 1000 seeds |
| reference, worst R12 | 58 % of best | offline 68 % | 72.8 % native |
| 39.5 % reported for at least | 0.48 s | 0.40 s | 0.50 s |
| first eclipse's bottom | 35.4 % | 34.99 % | 35.38 % (offline) |
| trip_at_39 fails R7 | 1000 of 1000 | not flown | 1000 of 1000 |
| the wrong planners under the floor | on every seed | planner_no_eclipse 192 of 200 | **184 and 192 of 200** |
| command set A before 54.5 % | fits | **12 of 1000 do not** | **37 of 1000 do not** |

What the prediction missed: that a smaller heater lets the wrong planners survive the two eclipses of a
level 2 run (the largest miss: it rules the heater out), and that a higher first eclipse's bottom brings
54.5 % before command set A is over. R12 and R11 at 0.6 W were also estimated too high.
