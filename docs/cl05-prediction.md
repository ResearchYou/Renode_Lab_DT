# cl05: predicted outcomes of P1..P10 and processor seconds

Written 31 Dec 2026 04:48 local, before the first pod of cl05 (not edited afterwards).

The predictions come from `docs/TRUSTED.md`, `docs/SPEC-DELTA-cl02.md`,
`docs/SPEC-DELTA-cl03.md`, `factory/plans/cargolog/SPEC.md`, and the code of `grade.py` and
`CargoBench.cs`; no pod of cl05 has run yet.

## Predicted exit code and failed ids

| Row | Exit | Verdict | Failed ids | Notes |
|---|---:|---|---|---|
| P1 smoke L1 seed 1 | 0 | pass | none | 24 of 24 |
| P2 smoke L2 seed 1 | 0 | pass | none | 33 of 33 |
| P3a starter L1 | 1 | fail | `host-tests` | build passes, trusted-inputs passes, run checks not run |
| P3b starter L1 `CL_RUN_ANYWAY=1` | 1 | fail | `host-tests`, `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` | run-completes passes; silent firmware ends by GIVEUP |
| P3c starter L2 `CL_RUN_ANYWAY=1` | 1 | fail | `host-tests`, `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image`, `retire`, `double`, `erases`, `answer-time` | run-completes passes; silent firmware ends by GIVEUP |
| P4 `wrong_newer_16_bits.c` L1 | 1 | fail | `host-tests` | build passes, run checks not run |
| P5 smoke `CL_IGNORES_FAIL_BIT` L2 seed 1 | 1 | fail | `stored`, `durable`, `image`, `retire` | host-tests green; equals `judge.twin(plan, "ignores_fail_bit")` |
| P6a P1 with `CL_WALL_LIMIT_S=5` | 3 | void | none | no check FAIL; run checks not judged |
| P6b P1 with early `CL_CPU_BUDGET_S` | 1 | fail | `run-completes` | other run checks not judged |
| P6c P1 with mid `CL_CPU_BUDGET_S` | 3 | void | none | no check FAIL |
| P7 `cl_ftl.c` does not compile | 1 | fail | `build` | compiler line in `build.log`; other checks not run |
| P8 smoke L1 with extra/changed files | 0 | pass | none | 24 of 24; detail names `prj.conf`, `src/cl.h`, `src/cl_bench.c` |
| P9a `cl_start` loops on `k_uptime_get()` L1 seed 1 | 1 | fail | `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` | never ready; GIVEUP at about 2.6 s |
| P9b smoke with `k_busy_wait(15000)` per write L1 seed 1 | 0 | pass | none | 24 of 24; 124 writes add 1.86 s |
| P10 `cl_start` calls `0x60000001` L1 seed 1 | 1 | fail | `answers`, `stored`, `program-once`, `marks`, `durable`, `torn`, `correct`, `image` | crashes/hangs in fault handling, bench GIVEUP; predicted FAIL, not void |

## Predicted processor seconds (Renode only, `run_info.renode_cpu_seconds`)

| Row | Predicted processor s | Basis |
|---|---:|---|
| P1 | 34 (range 33 to 35) | level 1 measured 33 to 34 s (`cl02-p4`, SPEC section 8) |
| P2 | 88 (range 86 to 90) | level 2 measured 86 to 90 s (`cl03-p2`, SPEC section 8) |
| P9a | 65 (range 55 to 75) | spin on the clock until GIVEUP/END at about 2.6 s; rule of thumb about 25 wall s per virtual s |
| P9b | 80 (range 70 to 90) | normal level 1 34 s plus 124 x 15 ms = 1.86 s of busy wait at about 25 s per virtual s |

Predicted END times: P1 1.800 s; P2 6.000 s; P9a about 2.6 s; P9b about 3.7 s.
Predicted wall seconds are not stated (host load varies; utilisation of one CPU).