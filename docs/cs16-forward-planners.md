# cs16: two correct designs the host suite did not know

The host suite of cs14 and cs15 asked two kinds of planner what they have in common: a prediction of the
charge at the eclipse with the payload **off** from now on (the reference), and a fixed threshold. A third kind
predicts the charge with the payload **running** until the eclipse; the array then gives less than the loads
take, so its prediction lies below the charge of now. Five of the six personas of the round on `cs15-l2` wrote
this one first, with the 20 points of reserve the statement names, and all five failed
`planner-on-at-140-with-20-s-to-eclipse`: 70 % less the drain of 20 s is far under what they ask for.

## The third kind keeps both limits

200 draws of `budget.py`'s plant, 44.0 % floor and 30.0 % share, as in `cs15-planner-range.md`
(`factory/plans/carpatsat/forward_planners.py` of the hub):

| Planner | Below 44.0 % | Worst true charge | Below 30.0 % share | Worst share |
|---|---:|---:|---:|---:|
| reference, payload off, reserve 20 | 0 | 58.14 | 0 | 43.5 % |
| payload running, reserve 0 | 0 | 45.26 | 0 | 83.1 % |
| payload running, reserve 4 | 0 | 49.45 | 0 | 73.8 % |
| payload running, reserve 12 | 0 | 57.27 | 0 | 55.4 % |
| payload running, reserve 20 | 0 | 58.82 | 0 | 36.4 % |
| payload running, reserve 24 | 0 | 58.82 | 9 | 26.3 % |
| the five personas' own formulas | 0 | 58.82 | 0 | 33.0 to 38.1 % |

The statement promises 4 to 20 points: reserve 0 is 1.3 points above the judged floor, 24 fails.

## The cases now

A planner case holds for every planner that keeps both limits, or it is not in the suite.

| Case | Charge, sun left | Asked | Why every kind agrees |
|---|---|---|---|
| `planner-eclipse-off`, `planner-off-in-eclipse` | 100 %, eclipse | off | the payload runs only in sun |
| `planner-low-charge-off`, `planner-off-already-on-119` | 60.0 and 59.5 %, 0 s | off | below the floor plus one eclipse, 60.4 % |
| `planner-random-low-with-sun` | 15.0 to 42.5 %, 20 s | off | with 22 points still to come it is under 64.5 %; 8 points of reserve ask for 68.4 % |
| `planner-high-charge-on`, `-on-state` | 90 %, 0 s | on | the highest demand is 24 points with hysteresis, 85.4 % and a report step |
| `planner-random-high-on`, `-on-state` | 90.5 to 100 %, 0 s | on | as above |
| `planner-full-with-20-s-of-sun-on`, `-on-state` | 100 %, 20 s | on | the most careful drain (4.2 W array, loads +4 %, 7.6 Wh) leaves 86.9 % |

What went or moved, and two faults found on the way:
- `planner-on-at-140-with-20-s-to-eclipse` went: it is the false failure.
- The low charge was drawn up to 59.5 %. A planner of the first kind with 8 points of reserve, which the statement
  promises, says yes from 51.5 %, so about one draw in five would have failed it.
- The high charge was drawn up to 124.5 %, which no gauge reports.
- 85 % at 0 s was the exact demand of the reference's constants with 24 points; with 14.4 points for the eclipse it is
  85.4 %. Now 90 %.
- The driver gave a sun without array power (`array_w10` 0). It now gives 4.5 W.

`accepted/forward_planner.patch` is the third kind and a `pass` row of the matrix; `tests/test_hostsuite.py` holds
twelve members of the three families against the suite.

## The record count after both copies were lost

`record-repair-store` damages both copies and stores again. The suite wanted generation 3, the count the reference
still has in RAM. Three of the six personas took two damaged copies for a first boot, as the header describes it,
and stored generation 1 in both copies. Nothing is lost by that, and the bench never damages both copies. The case
now takes either count, and still fails a store that writes one copy only
(`test_a_store_after_both_copies_were_lost_may_count_from_one_again`).

With both changes the first level 2 submission of each of the five personas passes the host suite.
