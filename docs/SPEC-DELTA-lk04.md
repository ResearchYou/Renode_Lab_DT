# What build step 2's first half measured against the SPEC

No sentence of the SPEC or of `link.py` was changed and no limit was tuned. Runs are under
`~/lab-runs/lk04/`; the report is `~/lab-reports/20261226/lk04.md`.

## The plan's end (SPEC section 4)

`link.draw` sets `end` to `(t // 100000 + 3) * 100000`, where `t` is 200 ms plus the sum of
every step's `gap` and `limit` (`link.py:255`). SPEC section 4's table gives L2's planned end
as 31..37 s (SPEC.md:185), while SPEC section 2 says the plan's end is the sum of all gaps
and limits (SPEC.md:82).

Over 4000 plans (levels 1 and 2, seeds 1..1000 and 50001..51000), `t` lies in 7.1168..7.8796 s
(level 1) and 30.800650..36.806287 s (level 2), all inside the SPEC's 8.1 s and 37.0 s
planned ends. The written `end` lies in 7.4..8.1 s (level 1) and 31.1..37.1 s (level 2);
level 2 seed 50146 has `end` 37100000 us (37.1 s), 0.1 s above the table's 37 s, entirely
from the three-stamp margin after `t` = 36.806287 s. `tests/test_plan_range.py` checks `t`
against the SPEC planned end and `end` against the 3-stamp formula.

## Host suite cases and wrong-codec switches (SPEC sections 6, 7)

The host suite has five cases, one per pure function, holding the worked examples of SPEC
section 7. The three wrong-codec switches of `trusted/smoke/smoke/ml_frame.c` are
`WRONG_FCS_INIT` (check start value 0x0000), `WRONG_NO_STUFF` (no byte stuffing: a 0x7E or
0x7D body byte is emitted raw) and `WRONG_ACK_NO_MOD` (the sequence difference in `ml_acked`
is not taken modulo 8). With none of them defined the compiled code is unchanged.

## Proposed SPEC changes

None beyond noting the 3-stamp margin in section 4's planned-end table.