# Host model

`yard.py` is a byte copy of `factory/plans/raillock/yard.py` of the factory hub (sha256
`b913f2cd9ffd47288ee56e1d5786f50d6453d4cc61810a88a2d2c7bd002def3e`).
It is not changed here: the plan writer, the judge and the tests import it, and `InterlockingPlant.cs` is its port. A change
goes into the hub's file first and is copied. What build step 1 found in it, and where the twin still differs:
[`docs/SPEC-DELTA-rl04.md`](../../docs/SPEC-DELTA-rl04.md).
