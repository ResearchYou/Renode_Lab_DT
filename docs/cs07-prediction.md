# cs07: prediction, written before any flight of cs07 (26 Dec, start 01:45 EET)

Reasoning only: no run of budget.py or flight.py yet in cs07. Known before: cs04 at 100:1 (40 seeds),
cs05 and cs06 at 150:1 (600 and 1000 seeds).

Level 2 length is not a guess. The run ends a fixed bench time after eclipse 3 begins (what the ground
and the faults do keeps its bench time, cs05): 10 000 (latest end of eclipse 1) + sun + orbit + 10 200 ms.
That gives 82 000 ms at 150:1, the value in the tree; at 100:1 it gives 112.9 s, not cs04's 124 s.

| ratio | L2 length, s | ref L1 / L2 of 1000 | worst R11, % | worst R12, % | trip_at_39 fails R7 of 1000 | whenever_sun / no_eclipse fail R11 of 200 | never fails R12 of 200 | set A late of 1000 | first eclipse bottom, % |
|---|---|---|---|---|---|---|---|---|---|
| 100 | 112.9 | 1000 / 1000 | 52.5 | 68 | 1000 | 200 / 200 | 200 | 0 | 37.2 |
| 110 | 104.5 | 1000 / 1000 | 52.0 | 65 | 1000 | 200 / 200 | 200 | 0 | 36.8 |
| 120 | 97.5 | 1000 / 1000 | 51.6 | 62 | 1000 | 200 / 200 | 200 | 0 | 36.3 |
| 125 | 94.4 | 1000 / 1000 | 51.3 | 60 | 1000 | 200 / 200 | 200 | 0 | 36.1 |
| 130 | 91.5 | 1000 / 1000 | 51.0 | 58 | 1000 | 200 / 200 | 200 | 0 | 35.9 |
| 140 | 86.4 | 1000 / 1000 | 50.4 | 56 | 998 | 200 / 200 | 200 | 0 | 35.4 |
| 150 | 82.0 | 1000 / 999 | 49.8 | 53 | 920 | 200 / 200 | 200 | 0 | 35.0 |

Predicted choice: **120**. The R11 limit of the rule (51.5 %) and the R12 limit (60 %) bind; trip_at_39 does
not (39.5 % is reported for 0.5 point over the drain, about 0.38 s x 150 / ratio, on a 100 ms report grid:
four reports, more than R7's 400 ms, from about 140:1 down).
