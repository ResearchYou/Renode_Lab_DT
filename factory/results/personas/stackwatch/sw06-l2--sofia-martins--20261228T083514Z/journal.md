# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the given files. Level 1 code is already in watch.c / watch_pure.c.
Things I wrote down:
- New kinds: 3 overflow, 4 hang, 5 silent. For 3/4/5 only the job id is set (pc=lr=code=context=0).
- Record write costs ~523 us/word, so a 9-word record is ~4.7 ms. That is why the pump must be switched off first and why a job's own time limit starts only after sw_job_begin returns.
- Silent death: need to keep (job id, worker) in store words 64..127 while a job runs; at boot if an unfinished job exists and no valid record newer than its start, write kind 5 before the boot report.
- Hang: healthy job <= 36 ms, hung must be recorded within 100 ms (clock grain 2 ms). So timer between 40 and ~95 ms; still need time to write the record.
- Overflow: stack check reason (2) -> kind 3, job id of current worker.
- Words/abbreviations not explained: DEPTH, ESF, MPU, "twin", K_ERR_STACK_CHK_FAIL. I will check the given headers/compiler.

First run with the untouched starter just to see the bench log format and what fails.
Expect: level 1 checks pass, new level 2 checks fail (no kinds 3/4/5, no active job tracking).
Result: 21/36, 5 checks failed. Also life 2 panic recorded job 1 instead of 26: `sw_job_current()` returns the WORKER (1..3), not the job id now. I noted this because the statement says job ids 10..99 come only through the hooks.
From bench.log I also saw: BODY is logged right after sw_job_begin returns; resets happen ~186 ms after BODY; a cut during a panic record leaves the torn slot invalid and the old record is reported.
Math/design notes:
- 9-word record = about 4.7 ms. For the 60 ms hang timeout: 60 ms > 36 ms healthy max + clock grain, and 60 + 4.7 < 100 ms deadline.
- Store words 64..127: 64 is ack seq; I use 65..70 for 3 workers x (job id, baseline seq). Job 0 means idle. Write baseline first, then job id; on end clear job id first.
- Silent record is owed iff an active marker exists at boot and newest valid seq <= baseline seq.

Block 1 edits (still uncompiled): added store layout macros, active-job arrays, job_of(), the 60 ms k_timer supervisor callback (kind 4), and changed the fatal handler to map K_ERR_STACK_CHK_FAIL to kind 3 and use stored job id instead of worker number.
Feeling: confidence 2/5, frustration 2/5. Store-write timing is the scary part.
Next block: finish sw_app_start (silent record at boot) and the two hooks, then build/run.
BLOCK DONE

## Block 2 (~min 20)
Doing: added boot silent-death check (active marker in store and newest seq <= baseline -> build kind 5 record in sw_next_slot, write it before boot frame, clear markers), started the 1-tick periodic supervisor timer, and implemented sw_job_begin/sw_job_end to store (job id, baseline seq) and RAM start tick per worker.
Expect: build OK; record-content job ids now match (26, 98, 77, etc.); overflow kind 3 with job; hang kind 4 with pump off near 60 ms; silent kind 5 at boot after life 6; cut boot maybe now reports silent kind 5 for job 77 because that life left no complete record.
Feeling: confidence 2/5, nervous about timer ISR calling record_and_halt and about extra store writes in healthy lives.
Running now.
Result: all 15 checks and 36/36 points passed on first run with this code (seed 581278629). Record-content, restart-hold, overflow, supervision and silent-death all went from FAIL to PASS. The log shows the supervisor catching the hang near 60 ms, the stack overflow recorded as kind 3 with job 26/97, and the silent record written before the boot frame.
Feeling: confidence 5/5, relief 5/5. The timing budget math (9 words * 523 us, 60 ms timeout between 36 ms and 100 ms) matched the twin.
Language feedback for later: "BODY", "DEPTH", "ESF", "MPU", "torn slot" and "the given code's" are not defined in a glossary; I inferred them from the log and headers. Also the statement's "job ids are now numbers 10 to 99, told only by sw_job_begin" could say explicitly that sw_job_current returns the worker number.
Session passed in block 2. Waiting for the feedback form.
BLOCK DONE