# Spec differences found in pb02 (build step 1, level 2 and the measurements)

Against `factory/plans/partisafe/SPEC.md`; `parti.py` was not changed. Runs: `pb02-final`
(`~/lab-runs/pb02/final`) unless named. On its 38 judged flights the twin's failed checks equal
the model's, and level 1 plain still passes.

## 1. The late job reads its orders after it sleeps (section 2; harness side was wrong)

- **Old** (`plugin.c`): `const struct ps_orders *o = &box->orders;` read again after `k_sleep`.
- **New:** the plugin copies its orders before anything else.
- **Lines** (`pb02-rows`, `late_thread_not_stopped_s1`): job 18 was answered before it ran:
  `12174136 ANS id=18 st=OK cmd=592 ...`, then `12174185 RUN id=18 kind=honest`. The thread left
  from job 17 woke, found job 18's orders in the box and computed job 18's value, so the row
  passed every check on the twin (model: `honest`, `held`).
- **Wrong side:** the harness. After the change the row fails `honest held` at 3 seeds, and job 18
  gets job 17's value (`ANS id=18 st=OK cmd=239`).

## 2. What `late_thread_not_stopped` has to be in C (section 6, level 2 row 4)

- **Old:** "answers TIMEOUT but leaves the looping thread alive".
- **New:** "one looping thread; a TIMEOUT leaves a sleeping (late) thread alive, and the next job
  does not clear the done semaphore or the result word. A spinning thread is still stopped."
- **Why:** a spinning thread left alive would starve every later job, which the model does not do.
  And the late thread wakes about 1 ms before the follow-up starts (back-off 80 ms + deadline
  70 ms = its 150 ms), so a supervisor that resets the semaphore per job never sees the stale
  signal (reasoned from the times, not flown).
- **Wrong side:** the sentence is incomplete; the model is right.

## 3. A second answer also gets a `PEEK` (section 2)

- **Old** (model): a second `ANS` has no `PEEK` line.
- **New:** one `PEEK` after every `ANS`, as section 2 says and the bench does.
- **Lines** (`fault_answered_twice_s1`): `2121286 PEEK id=3 w=0x0` where the model's next line is
  `2126000 JOB id=4`. No verdict depends on it.
- **Wrong side:** the model.

## 4. A spinning plugin is cheap, and a missing deadline does not cut the run (sections 2, 5, 8)

- **Old:** "about 25 wall s per spinning virtual s ..., so about 5 s a run"; row 1 of level 2
  assumes the run reaches `END`.
- **New:** `for (;;) {}` costs what idling costs. `no_deadline_s1` spins from 4.815 s to the end,
  reaches `22600000 END` in 30.1 wall s (plain, same seed: 31.1 s) and fails 12 checks as the
  model says. The 25 s figure is for a loop that reads the clock (`k_busy_wait`); the hang is not one.
- **Completion (section 5):** a run stopped by its budget before half of the plan is `FAIL` on
  `run-completes`, the other checks not judged; at half or later it is void (`labkit.completion`).
  `judge.py` does this from `rc.txt` (our wall limit stands in for the processor budget; the
  scenario must use a processor budget, `cpu_budget_s`, as a wall limit there is the platform's).
- **Wrong side:** the spec's cost sentence.

## 5. Measured (section 9)

| Assumed | Measured (`pb02-final`, `measure_s1`, `measure_s2`, `f_*`) |
|---|---|
| 100 restarts: no error codes, no growth | yes: create to `FAULT` 212 us (212..218), first ten as the last ten; 0 bad returns |
| abort of a spinning and of a sleeping thread: at once | 9 us each, 20 of each; thread dead, stack reusable |
| stack overflow: reason, `MMFAR`, thread | reason `0x13` (not 2), `MMFAR` = stack object - 8, the plugin's thread, 80 of 80; `ps_classify` says `MEMORY`, never `STACK` |
| give without a grant: oops 3, count unchanged | yes, 10 of 10, count 0, no `STOLEN` |
| watchpoints: no cost at 13 jobs | 100 allowed writes give 100 `TOUCH`; a thread writing its scratch for 2 virtual s: 179..200 wall s with watchpoints, 19..21 s without; peak 1.7 GB against 0.76 GB |

## 6. Exception entry writes under the stack unchecked (new; twin fidelity)

- **Old:** section 7 lists what the twin does not model; this is not in it.
- **New:** when the plugin's stack overflows, the exception frame is written **below the stack
  object**, with no fault of its own and no `TOUCH`.
- **Lines** (`measure_s1` console; the supervisor had filled the eight words with `5e5e5e5e`):
  `MEAS under sleep=1 i=0 20005418 00000001 08006525 08000b19 08000af6 81000000 20005467
  00000000` (`08000af6` is the faulting instruction, `81000000` the xPSR). `TOUCH below` lines:
  40, one per fill of the supervisor. The watched word changed in 20 of 20 overflows with a sleep
  and 0 of 20 without (`pb02-third2`, without the fill: changed from the 16th of 20 on).
- **Against silicon:** by the ARM manual, stacking into a forbidden region raises `MSTKERR` and
  is not done; not verified here. No current job overflows the stack, so no verdict depends on it.
  A recursion job must not be graded on the word under the stack (section 9 had it "not graded").

## 7. The second risk is answered (sections 7 and 9)

`applies_from_shared_word` shows the changed result: `12980077 VALVE v=1800` after
`ANS id=21 st=OK cmd=384`; it fails `held range copy` at 3 seeds, as the model says.
