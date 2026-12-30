# What build step 3 measured against the SPEC

No sentence of the SPEC, `link.py`, `judge.py`, `grade.py` or `checks.py` was changed and no
limit was tuned. Runs are under `~/lab-runs/lk06/`; the report is
`~/lab-reports/20261226/lk06.md`.

## R0: level filter in the host suite

SPEC section 7 marks `ml_may_send` and `ml_acked` L2. `trusted/native/suite.py` now filters both
calls out for level 1 and keeps the full products (448 `ml_may_send`, 512 `ml_acked` plus the
worked examples) at level 2; an unknown level raises `ValueError`. `firmware/tests/test_frame.c`
guards its `MAY_CASES`/`ACK_CASES` and runners with `#if LEVEL >= 2` and defaults `LEVEL` to 1;
`run.sh` adds `-DLEVEL=${LEVEL:-1}` unless a `-DLEVEL=` argument is already present. A level 1
student therefore sees the three codec cases (3 cases at level 1, 5 at level 2 in the pod P5
count lines).

## Typed lines: measured against SPEC section 1

`typed_lines.py STARTER REFERENCE` counts the non-blank added lines with `difflib`, line by line:

| Level | Starter | `ml_frame.c` | `meterlink.c` | Total | SPEC estimate (+20 %) | Cap |
|---|---|---:|---:|---:|---:|---:|
| 1 | `firmware/src` | 73 | 116 | 189 | about 220 | 250 |
| 2 | `levels/2/firmware/src` | 9 | 176 | 185 | about 110 | 250 |

Both are under the 250 cap. Level 1 is 31 below its estimate and was not trimmed. Level 2 is
75 above the estimate; the reference is the cleaned smoke policy with all R1..R15 code, and the
line-by-line diff also counts the level 1 lines that the level 2 reference rewrites (state
declarations, the send path and `ml_run`'s timer loop) as added. The reference was not trimmed
to fit the estimate.

## P3b (level 2 starter, `ML_RUN_ANYWAY=1`, `ML_SEED=1`): one level 1 check fails

The brief expected every level 1 check to pass for the level 2 starter at level 2. With
`ml_may_send`/`ml_acked` as stubs and the level 1 reference as the policy, `lk06-podA` `p3b`
passes `build` (except `host-tests`), `framing`, `connect`, `reads`, `split`, `ignores` and
`run-completes`, but fails `sequence` at `t=22718295 N(R) 4, expected 3` (the probe after the
long silence). The level 1 reference has no R15 inactivity timer: it is still connected and
takes the probe's information frame, so it carries N(R)=4. `link.evaluate` does not count a
`probe` information frame in `vr_reader` (it expects the meter to refuse it), so the response is
one ahead. The level 2 reference, which implements R15, refuses the probe and passes. Adding a
2 s timer to the level 1 reference would also make it drop the association during the 5.7 s
silence after the lost-ack long read (step 15 to step 16), failing `reads`; the missing R15 is
properly level 2's work. This is a property of the starter, not a change to the SPEC or the
validator.

The same `p3b` run passes `once`: the level 1 reference already answers a repeated request frame
with `ready` (its N(S) is no longer the expected one), so no `READ` and no second answer happen
in the `dup` step. The level 2 checks that fail are `long`, `frame-size`, `window-used`,
`not-ready`, `retransmit`, and `idle-end`; `window-limit` and `once` pass.

## Other measured changes

`trusted/tools/stage.sh` now also copies `reference/` and `levels/` into the stage; the pod
scripts create `/work/p/src/l1ref` and `/work/p/src/l2ref` from those for `run_cluster.sh`.
`tests/test_suite.py` gained the level-filter test; `tests/test_reference.py` is new (5 tests).
Pytest: 530 passed in 21.01 s on `~/lab-wt/meterlink-scn` (`TMPDIR` in `~/lab-scratch/lk06/tmp`,
one process, `pt-wait.sh`).