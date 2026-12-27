# uv15: prediction (written 2026-12-27 18:38, before any change and any build)

Change: one drawn seed at every level, processor budget of the run 200 / 200 / 250 s, a run stopped
at its budget fails `run-completes` only when it reached less than half of its planned virtual time
(else it is void), no 20 s wall floor, R9 and the statements reworded. Nothing that Renode loads changes.

## The never-sleeping firmware (`spin`)

uv14's spin rows ended with their last trusted stamp at 14.9 s of 60 (L1, 135 processor s), 15.4 of 65
(L2, 160 s) and 22.9 of 90 (L3, 210 s). Scaled to the new budgets:

| level | budget | virtual s reached | of planned | half is | verdict | evaluation wall |
|---|---:|---:|---:|---:|---|---:|
| 1 | 200 s | about 22 | 60 | 30 | fail | about 213 s |
| 2 | 200 s | about 20 | 65 | 32.5 | fail | about 213 s |
| 3 | 250 s | about 27 | 90 | 45 | fail | about 262 s |

L1 is the nearest to half: 1.35 times. The spin mutant is about 5 times slower than the reference, not
more than 10.

## Evidence files against uv14

0 of the compared files differ (reference seeds and every matrix row but `spin`; `renode.log` is not
evidence, and graded rows draw new seeds so they are not compared). Scripts, models, given files,
references and patches do not change. `EXPECTED` needs no change; `margins.json` keeps its worst values.

## Time of an evaluation (D1)

uv14 measured at most 0.979 wall s per processor s (L3 `spin-graded`) and at most 19.1 s of an
evaluation outside the run. A run that uses its whole budget ends at
250 x 0.979 + 19.1 = 263.9 s at level 3 and 200 x 0.979 + 19.1 = 214.9 s at levels 1 and 2, inside
290 s. At level 3 the budget still fits up to 1.083 wall s per processor s.
