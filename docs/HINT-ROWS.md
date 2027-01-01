# RailLock hint rows

Every hint of [hints.md](hints.md) that names a symptom, and a flown design with that fault (`trusted/mutations`, flight
`rl13mx`). `tests/test_hints.py` holds the named checks against the row's `always=` in `trusted/mutations/EXPECTED`.

| Level | Hint | Row | Checks the hint names as red |
|---:|---:|---|---|
| 1 | 1 | `silent` | `answers`, `points`, `aspect`, `lock`, `release`, `grant`, `safety` |
| 1 | 3 | `no_route_lock` | `lock`, `answers` |
| 1 | 3 | `ignores_occupied` | `lock`, `answers` |
| 1 | 4 | `no_point_stop` | `points` |
| 1 | 4 | `wrong_point_direction` | `points`, `run-completes`, `safety` |
| 1 | 5 | `green_before_detection` | `aspect`, `safety` |
| 1 | 5 | `green_at_fixed_time` | `aspect`, `safety` |
| 1 | 6 | `green_stays_on` | `aspect` |
| 1 | 7 | `no_point_timeout` | `answers` |
| 1 | 7 | `timeout_keeps_route` | `release`, `answers` |
| 1 | 8 | `section_release_l1` | `release` |
| 1 | 8 | `release_by_timer` | `release` |
| 1 | 8 | `release_never` | `release` |
| 2 | 1 | `starter` | `cancel`, `answers` |
| 2 | 2 | `cancel_ignored` | `cancel`, `release`, `aspect` |
| 2 | 2 | `cancel_keeps` | `cancel`, `release` |
| 2 | 3 | `cancel_immediate` | `cancel`, `lock` |
| 2 | 4 | `cancel_lock_forever` | `cancel` |
| 2 | 5 | `release_whole_l2` | `release`, `answers` |
| 2 | 6 | `no_debounce` | `debounce` |
| 2 | 6 | `free_latched` | `debounce` |
| 2 | 7 | `release_without_next` | `debounce`, `lock`, `safety` |
| 2 | 9 | `green_on_point_loss` | `aspect` |
| 2 | 9 | `redrive_on_point_loss` | `points` |
