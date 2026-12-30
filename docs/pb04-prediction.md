# pb04: prediction, written 2026-12-30 21:58 EET, before the first pod

| Run | What | Exit | Failed checks |
|---|---|---:|---|
| P1 | smoke, level 1, seed 1 | 0 | none (25 of 25) |
| P2 | smoke, level 2, seed 1 | 0 | none (39 of 39) |
| P3 | starter, level 1 | 1 | `host-tests`; run checks not run |
| P3a | starter, level 1, run anyway | 1 | `host-tests`, `unprivileged honest wall-write wall-read report held restart heartbeat` |
| P3b | starter, level 2, run anyway | 1 | `host-tests`, every run check but `run-completes` |
| P4 | `wrong_size_no_minimum.c`, level 1 | 1 | `host-tests`; no simulation |
| P5 | smoke `SW_NO_DEADLINE`, level 2, seed 1 | 1 | `unprivileged honest wall-write wall-read report deadline range copy object backoff quarantine once heartbeat` |
| P6a | P1 with `PS_WALL_LIMIT_S=3` | 3 | none FAIL |
| P6b | P2 with a small `PS_CPU_BUDGET_S` | 1 | `run-completes` |
| P7 | `supervisor.c` with a syntax error | 1 | `build` |
| P8 | smoke plus files that are not used | 0 | none |
| P8b | a static `ps_far` and `ps_below` of its own | 0 | none |
| P9 | own stacks, partition and aligned array | 0 | none: no `MapError` |

Renode processor seconds: P1 about 20, P2 about 40.
