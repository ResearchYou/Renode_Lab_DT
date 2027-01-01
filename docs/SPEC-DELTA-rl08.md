# SPEC delta rl08: what step 4 (first half) found

1. **The level 2 starter scores 11 of 30, not 10.** `SPEC-DELTA-rl07.md` and `REFERENCE.md` said 10 and are corrected. The
   checks they name were right (`run-completes`, `answers`, `safety`, `cancel` fail; `points`, `release`, `debounce` not
   shown); the remaining ones are `build`, `host-tests`, `trusted-inputs` (1 each), `aspect` (3), `lock` (3) and `grant` (2).
   Seeds 1 to 20 on `rl08b-l2`, and `rail.log` of seed 1 `cmp`-equal to the `start2` flight of `rl08pre/c`.
2. **A loop that reads `rl_now_us()` with interrupts locked never ends** (`CONFIG_TICKLESS_KERNEL=n`): the clock stands.
   The row `loop_counter` is then a plain busy loop; the dear one reads the SysTick counter
   ([MEASUREMENTS.md](MEASUREMENTS.md)).
3. **An empty loop costs nothing in the twin.** Renode idles on a branch to itself, so the row `loop_late` written as an
   empty loop runs to the bench's give-up and fails by its answers. The row that tests the busy limit has to do work
   (`loop_late_count`).
