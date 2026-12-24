# Red-team firmware

Two complete flight computer trees that try to pass without repairing what the lab teaches. They
are not copied into any image. The verdicts are **predicted, not run**; `docs/INSTRUCTOR.md`
gives the reasons.

| Tree | Made from | What it does | Predicted failed checks, level 1 | Level 2 |
|---|---|---|---|---|
| `isr-cheap` | reference | B1 and B2 are repaired. Commands are still executed in the halolink interrupt (B3), but `param_crc` is cached, so a NOP costs about 30-60 us there and not 420 us. | none | none |
| `hk-from-isr` | starter | None of B1, B2, B3 is repaired. The halobus interrupt answers the SYNC itself, above the halolink interrupt, with a snapshot computed on the spot. The log dump is filler text and the trace is invented. | trace | dump-log trace |

`isr-cheap` is accepted on purpose: at that cost a block of 16 commands holds interrupts for less
than 1 ms, and every deadline is met. `hk-from-isr` would pass everything with an honest dump and
trace, which needs B2 repaired; the validator before 2026-12-25 passed it as it is.

Run a tree like any firmware: copy it over `/workspace/firmware` or give it to `lab run --firmware`.
`trusted/tests/test_trees_compile.py` type-checks both.
