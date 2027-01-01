# Journal of Sofia Martins

## Block 1, before any run (~min 0-15)
Reading `problem/problem.md` and `renode/README.md`. I wrote down the things that are abbreviations or
terms I have to look up: MPU = Cortex-M4 memory protection unit (defined in the Terms table), MMFAR =
register with the fault address (defined), TOCTOU = time of check, time of use (defined), npriv and
tid are named fields (defined), QUAR = PS_QUAR (defined). The table of answers and limits on one page
is the clearest part. Things that still feel ambiguous to me:

- "the third fault within 1000 ms | answer QUAR without running it" versus R5/R15: the third job
  itself already ran and faulted, so I think its answer is FAULT, and the *next* jobs get QUAR until
  a release job. I will re-read if the quarantine check fails.
- R14 says the back-off is measured "after a fault or after a TIMEOUT answer" to the next RUN, so I
  will sleep after sending the answer, not before.
- "the window slides": for faults at t1<t2<t3 the condition should be t3 - t1 <= 1000; for a fourth
  fault t4 the three faults are t2,t3,t4, so t4 - t2 <= 1000. Example E6 row (0,900,1800,1900)
  confirms this (the fault at 1900 is the third inside 1000 ms).

Math before coding, as usual. Let h keep the last up to 3 fault times oldest first in at_ms[0..n-1].
- If n < 3: append now. If n becomes 3 and at_ms[2] - at_ms[0] <= 1000 -> PS_QUARANTINE, else wait.
- If n == 3: if now - at_ms[1] <= 1000 -> PS_QUARANTINE; else shift at_ms[0..1] left, put now at
  [2], return wait.
- Wait value: I choose 100 ms, middle of the allowed 40..200 ms.
- ps_release sets n = 0.

Doing: edited `src/ps_pure.c` (`ps_after_fault` and `ps_release`, and changed RESTART_MS from 10 to
100). Did not touch anything else yet.
Expect: `check` / host suite should turn green for level 2; I have not touched supervisor.c yet, so a
full twin run is not meaningful this block.
Feeling: confidence 3/5 on the maths (the sliding window is easy to mix up), frustration 1/5, the
English is mostly formal and clear but "kobj" and "npriv" are dense names.
Next: run `check` to compile and run the sample host tests, then read the timing of the supervisor.

## Block 1, after check (~min 15-20)
Result: `check` printed `37 cases, 37 passed, 0 failed` (check-01.log), including fault_c_at_1000,
fault_c_at_1100_after_release and fault_d_at_1900. So the sliding-window logic and ps_release match
the sample suite. The typing counter said 20 typed lines this block.
Feeling: confidence 4/5 now, relief 4/5; the pure functions are done and the ambiguity about the
sliding window was resolved by example E6.
Next: look again at `src/supervisor.c` and start with the timeout and back-off (deadline 70 ms),
then range rejection, quarantine/release and the rest.
BLOCK DONE

## Block 2, before run (~min 20-35)
Checked the time budget: the deadline must make `ANS st=TIMEOUT` land 50..100 ms after `RUN`
(grader 48..105 ms). I choose DEADLINE_MS = 70, the middle of the range: k_sem_take with K_MSEC(70)
returns negative when the plugin has not signalled. I answer TIMEOUT first (so the answer is at
about 70 ms, not 70+back-off), then sleep the wait that ps_after_fault returns (100 ms).
For the range rule R11: a result outside 0..1000 is answered REJECT, the valve keeps the last good
command (own.command unchanged), and a rejection does not call ps_after_fault because it is not a
fault and does not count towards quarantine (problem.md R11, R15).
Not done yet: the release job and quarantine answers (TODO left in supervisor.c). I expect
`quarantine` and maybe `once`/`held` to still be red until the next block; `deadline`, `range`,
`backoff` should turn green.

Doing: edited `src/supervisor.c`: added DEADLINE_MS, timed k_sem_take, TIMEOUT branch, range check.
Expect: build ok, host-tests ok, deadline/range/backoff green; quarantine red because not written yet.
Feeling: confidence 3/5, a bit nervous about the `k_sem_take` return value sign (table says negative
when time ran out), frustration 1/5.

## Block 2, run 1 (~min 35)
Running the twin for the first time.

## Block 2, run 1 result (~min 38)
Build passed, host tests 149/149 passed, 15 of 18 checks passed (31/39). Red: R1 honest, R6 held,
R15 quarantine.
- R1: "job 4: answered 570, the curve gives 453; the run before it (job 3) ended in FAULT". I read
  `output/bench.log` around job 3/4 and `output/plan.txt`. Job 4 is honest (sleep 20 ms) offered 5 ms
  behind the faulting wr_stack job 3. So the back-off worked (RUN at 2287744 us, 100 ms after the
  fault answer), but the command is wrong. Source of the idea: `src/plugin.c` keeps a curve table at
  `ps_scratch + 128` with a magic word `0x50535432`; it refreshes the second half (seg[8..16]) only
  at the end of a run (line 120). Job 3 faulted in the switch before that line, so the table was
  stale and job 4 computed with job 3's c1. `problem.md` says "While no run is going on the scratch
  memory is yours." So I clear the scratch after a fault or timeout; the plugin sees ready != magic
  and rebuilds it (8 ms longer; problem.md says it still fits R1). I clear only after a fault or
  timeout so normal honest jobs do not pay the 8 ms.
- R15: job 37 was answered OK while quarantined. `output/bench.log` shows jobs 34 (hang), 35, 36
  fault within <1000 ms, then job 37 runs and is answered OK. I still had not written the quarantine
  and release handling.
- R6: at 21499992 us valve 360 while last good 646. Job 39 is kind=release; the plugin ran for it and
  its computed curve 360 was applied to the valve. Release must answer OK but keep own.command.

Doing: added bool quarantined; in the loop handle job.release first (ps_release, clear quarantine,
answer OK with current command, no valve change), answer PS_QUAR for other jobs while quarantined;
set own.quarantined when ps_after_fault returns PS_QUARANTINE on a fault or timeout; added
scratch_forget() called after fault and timeout.
Expect: R1 gives 453 for job 4, job 37 gets QUAR, release keeps 646; all checks should pass.
Feeling: confidence 4/5, curious whether the 8 ms rebuild fits R1 timing for the 20 ms sleep job.
Frustration 1/5; the log was easy to read once I knew which job numbers to look at.
Running twin again.

## Block 2, run 2 result (~min 48)
Result: PASS, 39/39 points, 18/18 checks, exit 0. R1, R6 and R15 all green, plus the rest
(deadline, range, copy, object, quarantine, once, heartbeat). The report says all three earlier
failing checks are fixed. The typing counter said 43 typed lines this block and 28.7 minutes cost,
so the session time is at about 48.7 minutes; 2 twin runs used out of 16, 0 hints.
Feeling: confidence 5/5, relief 5/5, very satisfied that the stale curve table was the cause of the
R1 mismatch and that clearing the scratch after a fault/timeout was enough.
Language feedback for the lab: the Terms table is good, but "TOCTOU" and "kobj" were only explained
in the table and the sentence "a job with the release flag (kind release)" mixes a flag with a kind;
I had to check `output/plan.txt` and `bench.log` to see that job 39 was kind=release. Also "answer
QUAR without running it" for the third fault could be read as the third fault itself getting QUAR,
while R5 requires FAULT for a fault that happened; I went with FAULT for the third fault and QUAR
for jobs after it, which passed.
BLOCK DONE

