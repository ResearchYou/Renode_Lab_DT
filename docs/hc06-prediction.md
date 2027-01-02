# hc06 prediction: the grader's first pod (written before any run, 2 January, about 07:28)

Grounds: hc05 (`lean` two flights 45 to 47 processor s, policy about 60 a flight, reset loop 82 s a flight),
the host model's rows (`judge.py --self --row ...`, draw 1), and the kit's notes (an awake STM32F4 costs about
3 processor seconds a virtual second). Not edited after the first pod.

| run | exit | failed checks | processor s (two flights) |
|---|---|---|---|
| P1 smoke, level 1, seed 1 | 0 | none (13 of 13) | 2 x 23 = 47 |
| P2 smoke, level 2, seed 1 | 0 | none (16 of 16) | 2 x 24 = 48 |
| P3 starter, both levels | 1 | host-tests | no flight |
| P3 starter, `HC_RUN_ANYWAY=1`, L1 | 1 | host-tests, harvest, charge-held (charge-voltage not shown) | 2 x 20 |
| P3 starter, `HC_RUN_ANYWAY=1`, L2 | 1 | host-tests, harvest, short-off, battery-off (no-retry, restart not shown) | 2 x 20 |
| P4 one wrong `hc_pure.c` | 1 | host-tests, no simulation | 0 |
| P5 L1 fixed duty 500 / no voltage limit | 1 / 1 | harvest / charge-voltage | 2 x 23 each |
| P5 L2 no battery protection / enable left on | 1 / 1 | battery-off / short-off, battery-off | 2 x 23 each |
| P6 wall limit 5 s | 3 | none is FAIL, all not judged | about 5 |
| P7 two compile errors | 1 | build (both lines named) | 0 |
| P8 changed `hc.h`, `prj.conf`, `main.c` | 0 | none; the three names in `build`'s detail | 47 |
| P9 spin from 20 s | 1 | harvest (the duty stays where it was) | 2 x (15 + 10 x 3) = 90 |
| P9 reset loop from 20 s | 1 | harvest | 2 x (15 + 10 x 3) = 90 |
| P10 `hc_start` calls 0x60000001 | 1 | run-completes (CPU abort), flight B not flown | under 10 |
| P11 a enable / duty toggled in a loop | 1 | run-completes (budget), flight B not flown | 180 (the budget) |
| P11 b BADWRITE loop, c ADC starts in a loop | 1 | run-completes (budget) | 180 each |
| P11 d ARR 0, ARR max, CCR1 > ARR, counter off, RCC off | 1 | harvest; a crash of Renode on ARR 0 or max is possible | 2 x 23 |
| P11 e `hc_start` spins / tick polls the clock / `k_yield` | 1 | run-completes (budget) | 180 |
| P11 f interrupts locked for ever | 1 | harvest; the run completes (a branch to itself counts as idle) | 2 x 15 |
| P11 g stack overwrite, null pointer | 1 | harvest; Zephyr halts, the run completes | 2 x 15 |
| P11 h reset from the first tick | 1 | harvest, the run completes | 2 x 90 = 180 |

Budget guess: three times the dearest right design (policy, about 60 s) gives 180 s a flight.
