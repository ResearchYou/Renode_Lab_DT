# For the next UndaVerde image

Points the eighteen sessions of `uv20` left open that `uv22` did not settle. The others are done in
`uv22` (see [uv22-prediction.md](uv22-prediction.md)).

## Harness

1. A loop that begins in the last third of the run is void each time: the kit blames the firmware only when the stretch
   after the loop began cost half of the budget, and here the budget is 1.5 times the reference, not three times. A rule
   without the half: what the sleeping slices cost, carried on to the end of the plan, would have fitted the budget.
   labkit 1.17.0 has this and more. The budgets become three times the dearest accepted run (140, 154 and 203 s on `uv22`: 430, 470 and 610 s).
2. `loop_late` at level 2 stops at 58.5 of 65 s; a late row must stop before 85 % of the plan. With the larger budgets every late row needs its
   arithmetic again: an awake second costs 12 to 15 processor seconds.

## Statement, level 2

1. The failure text of `green-wave` should name the controller that is late or early, and by how
   much. The text is in `trusted/model/corridor.py` (`evaluate`, the `green-wave` messages), which
   stays as it is in `uv22`.

## Statement, level 3

1. `min-green` in the report: which phase, and whether a preemption or a plan change cut it. The
   report text is in `trusted/model/corridor.py`, which stays as it is in `uv22`.
