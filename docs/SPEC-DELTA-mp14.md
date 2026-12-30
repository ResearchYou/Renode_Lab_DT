# MedPanel mp14: one push press that no raw poll reads right

**What changed.** `panel.draw` keeps every draw of a seed and replaces one thing: the push press with
the odd number of extra closures (the first or the second, still drawn) is now closed for 10 ms, open
for 10 ms and then settled, with one extra closure. Its release has two short closures and is settled
after 5 ms. Both lie inside what the statements say (5 to 20 ms, 1 to 4 closures). The statements,
the limits, the checks and the plant are unchanged.

**Why.** Debouncing the push switch is one of the scenario's lessons, and a firmware that samples the
key raw every 10 ms (`key_poll_nodeb`) passed 28 to 32 of 100 plans: whether its poll met a closure
was a matter of the draw. A wrong design that passes three runs in ten is a grader defect, not a
`sometimes` row.

**Measured on the model** (seeds 1 and 50001 onwards, both levels):

| Design | Before | Now |
|---|---|---|
| `key_poll_nodeb` | fails 66 to 74 of 100 | fails 800 of 800 (200 a base and level) |
| `key_edge_nodeb` | fails all | fails 160 of 160 |
| the reference and every accepted alternative | pass all | pass 40 of 40 a base and level |

A raw poll reads that press as two at every phase for periods of 5, 7 and 10 ms; a raw poll of 20 ms,
longer than the longest bounce, reads every press once and stays a correct design
(`tests/test_plan_range.py`).

**Side effects.** A plan has 133 to 205 input edges (137 to 211 before). `key_poll_nodeb` is an
`always=encoder,step` row at both levels and its extra rows at seeds 3 to 6 are gone.
`docs/mp12-prediction.md`, `docs/mp13-prediction.md` and the two `-EXPECTED-first.txt` files describe
the plans before this change and stay as they were written; the first flight of level 1 (64 rows on
`mp12-l1`, run `mp14-l1-*`) agreed with them in every row.
