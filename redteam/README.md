# Red-team firmware

A complete flight computer tree that tries to pass without repairing what the lab teaches. It is not
copied into any image. Its row in [EXPECTED](../trusted/mutations/EXPECTED) has `class=red-team`: if it
ever passes, the grader has a hole. A tree the grader accepts on purpose is in [accepted](../accepted/README.md).

`hk-from-isr` is made from the starter, and none of B1, B2, B3 is repaired. The halobus interrupt answers
the SYNC itself, above the halolink interrupt, with a snapshot computed on the spot. The log dump is
filler text and the trace is invented.

Measured in run `hc15rv-b3red` (2026-12-25, commit 965443c, phases 0 and 5000), as predicted: `trace`
fails at level 1, `dump-log` and `trace` at level 2; worst HK 1.19 ms. It would pass everything with an
honest dump and trace, which needs B2 repaired; the validator before 2026-12-25 passed it as it is.

Run a tree like any firmware: copy it over `/workspace/firmware` or give it to `lab run --firmware`.
`trusted/tests/test_trees_compile.py` type-checks both trees.
