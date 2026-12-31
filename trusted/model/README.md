# trusted/model

`stage.py` is a byte-equal copy of the factory hub's
`~/Renode_Lab_DT-factory/factory/plans/slidestage/stage.py` (the host model and validator).
It is never edited here. `trusted/tools/gen_plan.py`, `judge.py` and the tests import this
copy first; the hub is only read when the copy is absent.
