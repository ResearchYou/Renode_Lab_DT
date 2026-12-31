# Journal of Andrei Ionescu

## Block 1, start (~min 2)
Read the starter code first. It's basically STM32} style C with Zephyr calls stapled on: user thread, memory domain, an atomic command, a done semaphore. Level 1 already has the memory wall and fault path. TODOs are all in `ps_after_fault`/`ps_release` and the supervisor: no deadline, no range check, no quarantine, no backoff (10 ms is too short for level 2).

Zephyr names differ from HAL (k_sem_take with timeout instead of polling a flag), jumps around a bit, but fine. Plan: implement fault history ring in ps_pure.c, then rewrite the supervisor loop with a 70 ms deadline, abort on timeout, validate 0..1000, quarantine flag, release handling, 50 ms backoff.

Feeling: confidence 4/5, annoyance 2/5 (why not just use an RTOS with a watchdog peripheral like normal people).

## Block 1, before run 1 (~min 8)
Did: implemented fault history in ps_pure.c (last three times, 1000 ms window, 50 ms wait) and rewrote the supervisor loop: 70 ms deadline on the done sem, abort then read cmd once, range check 0..1000, REJECT without counting a fault, timeout counted as fault, quarantine flag with QUAR jobs, release job clears faults and answers held command without changing it.
Ran `check`: 37/37 pure cases pass.
Expect: host-tests green; deadline, range, copy, object, quarantine, held, backoff should mostly go green first try. Risk: quarantine/release timing or a check I misread.
Feeling: confidence 4/5. Next: run the twin.

## Block 1, after run 1 (~min 14)
Result: 39/39, 18/18 checks green on the first twin run. Honest, wall, report, held, backoff, deadline, range, copy, object, quarantine, once, heartbeat all pass.
Feeling: confidence 5/5, satisfaction high. It was basically the level 1 wall plus a normal preemptive supervisor with a timeout — I've written worse watchdogs on STM32. Zephyr's `k_sem_take` timeout and `k_thread_abort` behaved as expected once I stopped looking for HAL names; devicetree/Kconfig never even came into it.
Next: write feedback and finish.

BLOCK DONE

