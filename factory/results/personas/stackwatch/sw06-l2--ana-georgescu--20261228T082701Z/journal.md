# Ana Georgescu — StackWatch level 2

## Block 1, start (~min 0)
Read problem.md and the given files (watch.c, watch_pure.c, jobs.c, watch_io.c). Level 1 solution is complete; pure functions need no change.
Plan:
- Persistent per-worker active-job marker in store words 65..67: packed (newest_seq << 8) | job_id, written in sw_job_begin, cleared in sw_job_end. At boot scan markers: if an unfinished job exists and newest valid record is not newer than its start_seq, build/find kind 5 silent record in sw_next_slot before the boot report, then clear markers.
- Map K_ERR_STACK_CHK_FAIL to kind 3 overflow, use tracked job id for the worker, code/context 0, pc/lr from esf.
- Supervisor thread (prio 1, sleeps 1 ms): track per-worker job id and body start tick; after 60 ms active -> kind 4 hang record with job id, pc/lr/code/context 0, pump off. Healthy jobs are <=36 ms.
Notes for realism: store writes 523 us/word means a full record is ~4.7 ms; overflow limit 3 ms after last DEPTH can only cover pump off, not record completion. Clock grain 500 us.

## Block 1, run 1 (~min 31)
Did: implemented persistent active-job markers (packed seq/job in words 65..67), boot silent-death recovery into sw_next_slot before the report, overflow mapped from K_ERR_STACK_CHK_FAIL with job id from the hook table, and a 1 ms supervisor thread with a 60 ms hang threshold.
Expected: level 1 checks stay green; new checks pass if timing margins hold.
Result: all 15 checks PASS, 36/36, 3.57 s virtual, CPU 5.87 s of 20 s budget. Overflow/hang/cut/silent-death all green on the first seed.
Feeling: confidence 5/5, satisfaction 4/5. Clean exercise, but the 3000 us overflow limit is misleading: 9 store words alone are ~4.7 ms at 523 us/word; the check clearly only bounds pump-off time from the last DEPTH line, not record completion. Worth telling mentors/students.
Next: nothing to fix; if asked, try another seed to make sure timing is not seed-luck.

BLOCK DONE