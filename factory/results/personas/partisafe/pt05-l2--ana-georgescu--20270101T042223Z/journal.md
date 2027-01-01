# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, then ps.h/ps_pure.h, ps_glue.c, main.c, plugin.c, starter supervisor/pure, tests, README.
Starter is level 1 with TODO(level 2) in ps_pure.c (fault history) and supervisor.c (release/quarantine, deadline, range).
Pure: ps_after_fault keeps the last two fault times, compares `now - older` <= 1000 -> PS_QUARANTINE, else backoff 80 ms; ps_release clears count.
Supervisor plan:
- release job: reset health + quarantine, answer OK, do not touch held command.
- quarantined: answer QUAR without running.
- otherwise run; wait done with 70 ms deadline.
- fault: abort, ps_after_fault (quarantine or sleep backoff), answer FAULT(kind, addr, tid).
- timeout: abort, ps_after_fault, answer TIMEOUT, backoff/quarantine.
- finished: read box->cmd once, abort, range-check 0..1000; REJECT outside (no command update), OK inside (atomic_set command).
Realism note so far: deadline 70 ms with a 20-30 ms honest sleep is fine; plugin v2 table init adds 8 ms on first run, still under 70.
Also note: given control loop is K_HIGHEST_THREAD_PRIO and heartbeat every 10 ms; supervisor must sleep, not spin.
Typing budget: keep edits compact.

## Block 1, run 1 (~min 5)
Doing: implemented ps_after_fault/ps_release and level 2 supervisor paths (release, QUAR, 70 ms deadline, range reject).
Checked: `check` -> 37/37 host cases pass.
Expect: build, host-tests, unprivileged, honest, wall-*, report, held, backoff, deadline, range, copy, object, quarantine, once, heartbeat all green; first real test on the twin.
Result: 36/39. Only R1 failed: job 4 (honest after wr_stack fault) answered 976 instead of 831.
Looked at bench.log: job 3 faults at the switch, before plugin.c refreshes the second half of its table at the end of the run. The first half was refreshed with job 3's c1 at line 71; the second half still holds job 1's c1. Job 4 reuses that half-refreshed table (ready == magic) and computes a wrong curve.
Realism note: a third-party plugin that mutates a shared scratch table and can fault mid-update is realistic; the contract says scratch is ours between runs, so we must reset it.
Fix: memset(ps_scratch, 0, PS_SCRATCH_LEN) before every run, so the plugin rebuilds its table (8 ms, fits R1 per statement).

## Block 1, run 2 (~min 20)
Doing: clear ps_scratch before each run (include string.h, memset).
Expect: R1 green, all 18 checks green.
Result: 39/39, all 18 checks green. Honest jobs still in time with the 8 ms table build every run; fault answers ~50 us after FAULT; back-off ~80 ms; timeout at 70 ms.
Feeling: confidence 5/5, satisfaction 4/5 — the only real gotcha was the plugin's table in shared scratch surviving a fault, which is a nice level-2 twist.
Mentor notes:
- Students will struggle with the half-refreshed curve table in ps_scratch after a faulting/timeout run; the problem says scratch is ours between runs but never says the plugin caches state there. Worth hinting "what state does v2 keep in scratch?"
- The starter uses K_FOREVER on the semaphore and writes the result without range check, so deadline/range/copy all come from the same wait+abort+read-once pattern.
- Realism: MPU regions/grant model matches Zephyr userspace; k_sem_give from a user thread without access grant -> oops reason 3 is right. One unrealistic detail: Renode is deterministic and the fatal handler lets ps_on_fault signal a semaphore from handler context (works, but on silicon I'd be careful with k_sem_give inside the fatal handler; Zephyr allows it in ISR-like context). The "plugin writes a wrong curve after a fault because table was half updated" is realistic for v2 vendor caching.
Next: none, task passed.

BLOCK DONE