# Journal of Ana Georgescu

## Block 1, before run 1 (~min 5)
Read the whole problem once. It is a userspace/MPU sandbox around a third-party
plugin: memory domain limits what it can touch, user thread per job, supervisor
answers every job exactly once.

Implemented in ps_pure.c: keep only the two most recent fault times besides the
new one; quarantine when the span first-to-third is <= 1000 ms; on the next fault
after a non-quarantining triple drop the oldest (source: problem.md R15/E6,
"fault_d = 0,900,1800,1900 quarantines at 1900"). Back-off 60 ms, inside 40..200.
ps_release clears the count.

In supervisor.c: release flag handled before quarantine -> OK, clear health and
quarantine, do NOT update own.command (held command stays). Quarantined jobs ->
QUAR without starting the plugin. Otherwise run with a 70 ms deadline; on fault
or timeout take sem result, abort thread, ps_after_fault, answer FAULT/TIMEOUT,
sleep back-off unless quarantined now. On normal completion read cmd ONCE after
abort, reject outside 0..1000 (no fault, held stays), else atomic_set own.command
then answer OK with the same copy so the checked number is the applied number.
Note: plugin's stack is in .user_stacks and Zephyr's MPU maps the whole stack
object; wall_init already grants scratch + libc, matching what the problem says
the plugin may reach.

Realism note: on real Cortex-M4 the fatal handler runs with IRQs masked and the
control loop heartbeat is timer-driven; a 10 ms deadline for ps_on_fault is tight
but the handler only copies a struct and gives a semaphore, so fine. I also
expect the TOCTOU write after k_sem_give to be preempted by the higher-priority
supervisor, so we abort before the 1800 lands in box->cmd.

Expect: host tests green, then the twin should pass most checks.
Next: run check for the pure suite, then run-twin.

## Block 1, run 1 (~min 18)
Result: check 37/37. run-twin 39/39, all 18 checks green on the first attempt,
23.4 s virtual, 17.4 s CPU, busy 0.44%.
Feeling: confidence 5/5, satisfaction 4/5. Clean problem, no hint needed.
Mentor notes (what to tell students):
- The key traps are TOCTOU (read box->cmd once after abort; never re-read from
  the box) and timeout-as-fault counting toward quarantine while REJECT does not.
- The fourth-fault window logic (0,900,1800,1900 -> quarantine at 1900) trips up
  anyone who stores only a fixed triple without dropping the oldest.
- Release job must NOT overwrite the held command; easy to miss because its OK
  is treated like a normal answer.
- Zephyr user stacks in .user_stacks are mapped by the MPU automatically; adding
  one's own stack partition would risk alignment panic.
Realism notes:
- On real nRF/Cortex-M4, k_sem_give from a fault handler is fine, but the twin's
  zero-cost MPU update and no pipeline/barrier modelling hide the usual
  DSB/ISB requirements around MPU changes (statement acknowledges this).
- In real firmware the 70 ms deadline via k_sem_take is clean, but k_thread_abort
  of a thread stuck in a tight loop works as on real Zephyr.
- The bench's fault timing (any 3 faults <700 or >1300 ms) is a convenient
  idealisation; on silicon, handler entry time and printk in the fault path
  (glue's PSFAULT printk) would add measurable jitter to the heartbeat.
BLOCK DONE

