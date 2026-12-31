# ss04 prediction: exit codes, failed ids, processor seconds (written before the first pod)

Written 31 Dec 2026 11:04 local, before the first pod of ss04 (not edited afterwards).
Basis: `docs/TRUSTED.md`, `docs/SPEC-DELTA-ss02.md`, `docs/SPEC-DELTA-ss03.md`,
`factory/plans/slidestage/SPEC.md`, `trusted/model/stage.py`, `trusted/renode/StagePlant.cs`,
`trusted/tools/grade.py`, `checks.py`, `judge.py`, and the flown references in
`~/lab-runs/ss02y` (`l1s1_ref`, `l1s1_ref_b`, `l1s2_ref`, `l1s3_ref` end at 2.4/2.4/2.6/2.5 s;
`l2s1_ref`, `l2s1_ref_b`, `l2s2_ref`, `l2s3_ref` end at 8.8/8.8/9.0/9.0 s).

## Predicted exit code and failed ids

| Row | Exit | Verdict | Failed ids | Notes |
|---|---:|---|---|---|
| P1 smoke L1 seed 1 | 0 | pass | none | 23 of 23; END 2.4 s |
| P2 smoke L2 seed 1 | 0 | pass | none | 35 of 35; END 8.8 s |
| P3a starter L1 | 1 | fail | `host-tests` | build passes; run checks not run |
| P3b starter L1 `SS_RUN_ANYWAY=1` | 1 | fail | `host-tests`, `answers`, `position`, `reported`, `no-loss`, `enable`, `soft-limit`, `pause`, `deadline` | stub never answers; GIVEUP, END 36.3 s; run-completes passes |
| P3c starter L2 `SS_RUN_ANYWAY=1` | 1 | fail | `host-tests`, `answers`, `position`, `reported`, `no-loss`, `enable`, `soft-limit`, `pause`, `deadline`, `home`, `path`, `stop`, `slip` | same; run-completes passes |
| P4 `wrong_*.c` as `ss_pure.c` L1 | 1 | fail | `host-tests` | build passes, no simulation |
| P5a smoke `no_ramp` L1 seed 1 | 1 | fail | `position`, `reported`, `no-loss`, `deadline` | host-tests green; `l1s1_noramp` |
| P5b smoke `ignores_slip` L2 seed 1 | 1 | fail | `answers`, `reported`, `slip` | host-tests green; `l2s1_slip` |
| P6a P1 with `SS_WALL_LIMIT_S=5` | 3 | void | none | no check FAIL; run checks not judged |
| P6b P1 with early `SS_CPU_BUDGET_S` | 1 | fail | `run-completes` | other run checks not judged |
| P6c P1 with mid `SS_CPU_BUDGET_S` | 3 | void | none | no check FAIL |
| P7 `slidestage.c` does not compile | 1 | fail | `build` | compiler line in `build.log` |
| P8 smoke L1 with extra/changed files | 0 | pass | none | 23 of 23; detail names `src/ss.h`, `prj.conf`, `src/ss_bench.c` as not used |
| P9a `ss_start` loops on `ss_now_us()` L1 seed 1 | 3 or 0/1 | no verdict predicted | see notes | spin until GIVEUP at 36.2 s; predicted cut by the 900 s wall limit (void, exit 3) before END, since 36 virtual s at about 25 processor s per virtual s needs about 900 s |
| P9b smoke polling the end of a move without sleeping L1 seed 1 | 0 | pass | none | 23 of 23; END 2.4 s; busy wait adds processor time |
| P10 `ss_start` calls `0x60000001` L1 seed 1 | 1 | fail | `run-completes` | CPU abort names PC `0x60000001`; other run checks judged as usual or fail |

Notes on P10: labkit 1.8.0 stops the run 2 s after `CPU abort [PC=0x60000001]` (exit 154),
completion blames the firmware and names the address in `run-completes`; the remaining checks
are judged from the log up to the crash (so they may also be red); the address is the point.

## Predicted processor seconds (Renode only, `run_info.renode_cpu_seconds`)

| Row | Predicted processor s | Basis |
|---|---:|---|
| P1 | 25 (range 23 to 28) | `ss02y` level 1 references: 23 to 28 s for 2.4 to 2.6 virtual s |
| P2 | 45 (range 37 to 51) | `ss02y` level 2 references: 37 to 51 s for 8.8 to 9.0 virtual s |
| P9b | 80 (range 65 to 110) | P1 25 s plus about 2.2 virtual s of busy polling at about 25 s per virtual s |
| P9a | 880 (range 700 to 900) | 36.3 virtual s of spinning at about 25 s per virtual s; the wall limit is 900 s |

Predicted END times: P1 2.4 s, P2 8.8 s, P3b/P3c 36.3 s, P5a 2.6 s, P5b 8.8 s, P8 2.4 s,
P9b 2.4 s, P9a none if cut by the wall limit (else 36.3 s).
Predicted wall seconds are not stated (host load varies).
