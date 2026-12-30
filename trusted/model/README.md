`link.py` is a byte copy of the hub's `factory/plans/meterlink/link.py`.
It was taken from hub commit `f5418989` (`~/Renode_Lab_DT-factory`).
Its sha256 is held in `tests/test_model_copy.py`; changing the file fails that test.
It is changed only by copying the hub's file again, never by editing this copy.
The hub path stays the fallback for `judge.py`, `gen_plan.py` and `stage.sh`.