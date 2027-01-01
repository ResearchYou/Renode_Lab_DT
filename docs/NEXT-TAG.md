# For the next UndaVerde image

Points the eighteen sessions of `uv20` left open that `uv22` did not settle. The others are done in
`uv22` (see [uv22-prediction.md](uv22-prediction.md)).

## Harness

1. A loop that begins in the last third of the run is void each time: the kit blames the firmware only when the stretch
   after the loop began cost half of the budget, and here the budget is 1.5 times the reference, not three times. A rule
   without the half: what the sleeping slices cost, carried on to the end of the plan, would have fitted the budget.

## Statement, level 2

1. The failure text of `green-wave` should name the controller that is late or early, and by how
   much. The text is in `trusted/model/corridor.py` (`evaluate`, the `green-wave` messages), which
   stays as it is in `uv22`.

## Statement, level 3

1. `min-green` in the report: which phase, and whether a preemption or a plan change cut it. The
   report text is in `trusted/model/corridor.py`, which stays as it is in `uv22`.
