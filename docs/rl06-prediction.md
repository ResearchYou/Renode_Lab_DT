# rl06 prediction (written 14:31, before the first pod)

Seed 1. CPU = Renode processor seconds. Rows not run after a red stage are not failed ids.

| Row | Exit | Failed ids | CPU s |
|---|---|---|---|
| P1 smoke L1 | 0 (24/24) | none | 50 |
| P2 smoke L2 | 0 (30/30) | none | 65 |
| P3 starter L1 | 1 | host-tests | no flight |
| P3 starter, RUN_ANYWAY L1 | 1 | host-tests answers points aspect lock release grant safety | 40 |
| P3 starter, RUN_ANYWAY L2 | 1 | host-tests answers points aspect lock release debounce cancel grant safety | 45 |
| P4 wrong_admits_or | 1 | host-tests | no flight |
| P5 no_point_stop L1 | 1 | points | 50 |
| P5 no_debounce L2 | 1 | answers points lock debounce grant safety | 65 |
| P6 wall 5 s | 3 | none | 5 |
| P6 budget below half | 3 (completion: marks show a sleeping processor, platform) | none | the budget |
| P7 does not compile | 1 | build | no flight |
| P8 extra files | 0, three names in the detail | none | 50 |
| P9a rl_scan without sleep | 1, busy limit at the 2 s mark | run-completes | 65 |
| P9b rl_start loops on rl_now_us | 1, busy limit at the 2 s mark | run-completes | 65 |
| P9c k_yield loop | 1, busy limit at the 2 s mark | run-completes | 300 |
| P9d never sleeps from 31.7 s | 0 (busy share since start stays below 0.6 to END) | none | 650 |
| P9e resets from 31.7 s on | 3, wall limit 900 s | none | 880 |
| P10 jump to 0x60000001 | 1, names 0x60000000 | run-completes | 15 |

Arithmetic: a sleeping board costs about 1 CPU s a virtual second (a flight of 57 s is 45 to 80 wall s),
plus 5 to 15 s of Renode start. A spinning STM32F4 costs about 25 CPU s a virtual second (contract
section 3): P9a, b = 15 + 2 s x 25 = 65; P9d = 31.7 + (57 - 31.7) x 25 = 664; P9c assumes 150 a
virtual second, so 2 s = 300. Busy share of the smoke, largest slice: 10 ms look 0.02, 5 ms look 0.04.
