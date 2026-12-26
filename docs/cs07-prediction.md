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

## Measured (added after the flights; nothing above was edited)

Predicted / measured. Full values with seeds: `docs/cs07-ratio-table.md`. Ratios 120 to 150 were flown at
200 seeds for every column but set A, so their worst values are not those of 1000 seeds.

| ratio | L2 length, s | worst R11, % | worst R12, % | trip_at_39 fails R7 | first eclipse bottom, % |
|---|---|---|---|---|---|
| 100 | 112.9 / 112.9 | 52.5 / 52.63 | 68 / 62.5 | 1000 / 1000 of 1000 | 37.2 / 35.75 |
| 110 | 104.5 / 104.5 | 52.0 / 51.99 | 65 / 60.0 | 1000 / 1000 of 1000 | 36.8 / 35.11 |
| 120 | 97.5 / 97.5 | 51.6 / 52.50 | 62 / 61.2 | 1000 of 1000 / 200 of 200 | 36.3 / 34.75 |
| 125 | 94.4 / 94.4 | 51.3 / 52.33 | 60 / 61.2 | 1000 of 1000 / 200 of 200 | 36.1 / 34.46 |
| 130 | 91.5 / 91.5 | 51.0 / 52.02 | 58 / 55.9 | 1000 of 1000 / 197 of 200 | 35.9 / 34.14 |
| 140 | 86.4 / 86.4 | 50.4 / 51.47 | 56 / 54.4 | 998 of 1000 / 194 of 200 | 35.4 / 33.52 |
| 150 | 82.0 / 82.0 | 49.8 / 50.93 | 53 / 56.0 | 920 of 1000 / 185 of 200 | 35.0 / 32.90 |

Reference passes, wrong planners, `payload_never` and set A: as predicted at every ratio flown (the
reference's one failing seed at 150, 660, is above the 200 flown there). Chosen: predicted **120**,
measured **110**. What the prediction missed is the first eclipse: its bottom is about 2 points lower than
predicted at every ratio, and it is the column that decides.
