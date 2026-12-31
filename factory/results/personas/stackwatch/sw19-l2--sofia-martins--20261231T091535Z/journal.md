# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, renode/README.md and the firmware files. This is level 2 of StackWatch, built on the level 1 solution already in watch.c / watch_pure.c.

Terms I had to look up / still unclear:
- MPU (prj.conf, problem "What this twin cannot see") — not defined in problem.md; only a hardware guard.
- "stack sentinel" / CONFIG_STACK_SENTINEL — not in problem.md; comment in prj.conf says overflow is caught at next context switch (reason 2).
- "tick", "grain of the clock": prj.conf has 2000 ticks/s => 1 tick = 500 us. Grain 500 us.
- "worker", "time sliced": jobs.c shows 3 workers (sw_job_current returns 1..3), jobs ids 10..99 called around the job by sw_job_begin/end.
- R9-R13 are requirement labels (not abbreviations).

Equations / numbers I wrote down:
- store write = 523 us/word; 9-word record = 9*523 = 4707 us.
- R9 overflow limit = 3000 us after last DEPTH => handler cannot write 9 words from scratch. Must leave <= 2500 us after the 500 us tick. So pre-write a record skeleton in sw_job_begin, before the job body (time limits count from BODY, after sw_job_begin returns). Then handler only needs kind/pc/lr/crc = 4*523 = 2092 us. 500 + 2092 = 2592 us < 3000.
- R10 hang limit = 100 ms + 2 ms grain = 102 ms. healthy <= 36 ms (bench), limit 40 ms. Supervisor threshold 100 ms (200 ticks). Skeleton for hang needs only kind and crc (2 writes = 1046 us), 100.5 + 1.05 = 101.55 ms < 102.
- R12 cut: torn slot is invalid; oldest complete record stays newest valid. If active job begun and no valid record newer than its start, a silent kind 5 is owed and goes into torn slot (sw_next_slot picks invalid first).
- R13 silent: store per-worker "job active" marker + start seq in user words 64..127. At boot: if active and newest seq <= start seq, write kind 5 with seq newest+1. Example job 42 seq 8 record: 53574154 00000008 00000005 0 0 0 2A 0 04079C1A (already matches sw_record_build in test).

Plan: keep watch_pure.c unchanged (host tests already match examples). Change watch.c: active markers in user words; skeleton prewrite in job_begin; finalize in fatal handler; supervisor thread for hang; boot silent-death check before report; restore old slot on healthy job_end so ring history is not lost.

First run is the untouched starter, just to see the level 2 report and log format (what a failing check prints, where CUT/STORE lines appear).

## Block 1, run 1 (~min 8)
Doing: ran untouched starter (seed 809463564) to read level 2 report and bench.log.
Result: 21/36, 10/15 checks. Failures:
- record-content: life 2 illegal_t job 31, record job was 3 (sw_job_current gives worker number 1..3, not job id).
- restart-hold: life 4 silent, pump on with no record to hold it.
- overflow: life 8, kind 1 not 3 (reason 2 fell into illegal branch), pump went off 114 us after last DEPTH, but record write took STORE 2643152..2647318 = 4315 us after last DEPTH.
- supervision: life 3 hang job 22, no PUMP 0 after BODY 1230295; reset at 1370800 (about 140.5 ms after BODY).
- silent-death: life 4 silent job 53, 0 silent records.
Cut check passed on starter: life 5 illegal_t job 92, STORE 18..22 (five record words) then DROP 23, CUT words=5, reset 92 us later; next boot reported record 2.
Observations: INJECT/BODY times are ~3 us apart; RESET for hang and silent lives is ~140.5 ms after BODY. BODY is written by jobs.c after sw_job_begin returns. STORE lines are ~523 us apart.
Feeling: confidence 3/5 in the maths, frustration 2/5 about undefined terms (MPU, sentinel) but the log makes the deadlines clear.
Next: implement in watch.c: one-word active marker per worker in words 65..67 (magic+job+start seq), supervisor thread checking 100 ms (200 ticks), overflow reason 2 => kind 3, active job id in record, boot silent record before report. Prewriting a record skeleton may be needed if record completion (not just pump) is timed; ask a hint about whether the 3000 us / 100 ms limits cover the whole record write or only pump off, because that changes the design a lot.
BLOCK DONE

## Block 2, coding part 1 (~min 20)
Took hints 1-6 (all six). What I learned:
- per worker job id from sw_job_begin, current worker from sw_job_current();
- overflow reason is its own reason; pc/lr not useful (record has pc=lr=code=context=0);
- supervision: kernel timer object that calls in interrupt context after a time unless stopped; one per worker; pick limit between 40 ms and 100 ms with room both sides (I will use 70 ms = 140 ticks, so even a full 9-word record write finishes by ~75 ms < 102 ms);
- hang: pump first, then record, then nothing; be careful what else writes the store.
Started watch.c: added ring state (last_seq), per-worker active job id array, three k_timers, one-word active marker words 65..67 with magic + job + start seq; replaced record_and_halt with emit() that writes a full 9-word record and updates ring/last_seq; fatal handler now maps reason 2 (K_ERR_STACK_CHK_FAIL) to kind 3 with zero pc/lr/code/context, uses the active job id per worker (fallback to worker number for level 1 internal faults).
Typed about 47 lines this block (over the 30 pace, so this block costs 40 min). Still to do in watch.c: boot silent-death check and marker clearing, job_begin/job_end with markers/timers, hang expiry callback. Then build/run.
Feeling: confidence 4/5 on the logic, but worried the 47 lines already used most of the 60-line allowance (I did not type in the journal, hope that is free).
Next: finish watch.c, then check build with run-twin.
BLOCK DONE

## Block 3, run 2 (~min 55)
Doing: finished watch.c. sw_job_begin writes marker word 65+(w-1) = 0xAC000000 | job<<16 | last_seq, stores job id, starts one-shot 70 ms timer. sw_job_end stops timer, clears job id and marker. hang_expiry turns pump off first then emit kind 4. Boot loads ring, scans markers; if a marker is active and its start_seq >= newest seq, emits silent kind 5 (seq newest+1) before the boot frame, then clears markers. Overflow uses reason K_ERR_STACK_CHK_FAIL, kind 3, pc=lr=code=context=0, job of current worker.
Typing: 47 lines this block (31.3 min charged).
Expect: record-content fixed (job 31/92/17/25/22/53), overflow kind 3, supervision pump off ~70 ms with kind 4, silent death kind 5 at next boot, cut still pass with silent record into torn slot.
Result: run 2 seed 603337601 built and passed all 15 checks, 36/36 points: 5 fixed, 0 broken. Overflow, supervision, cut and silent-death all green. The 70 ms timer worked (no healthy job flagged), the silent record was written at next boot before the report, and the cut test still passed.
Feeling: confidence 5/5, relief 5/5. The math was right: 523 us/word meant 9-word record = 4.7 ms, and the 70 ms threshold was safely between 40 ms healthy and 102 ms deadline, so no skeleton prewrite was needed. I still wrote down that adc/MPU/sentinel terms were not defined in problem.md.
Next: session passed; write feedback.json when the harness gives the schema.
BLOCK DONE

