# Journal of Ioana Popescu

## Block 1, before run 1 (~min 12)
Read problem.md section by section and the starter watch.c. Level 1 code is clear. I added an `active_job[3]` array set by `sw_job_begin`/`sw_job_end`, and in the fatal handler I treat `K_ERR_STACK_CHK_FAIL` as kind 3 using the job id of the current worker. I also changed illegal/panic job to use the stored job id instead of the worker number. For overflow I left pc/lr/code/context zero because the problem says so.
Expect: build and host tests pass, level 1 checks should still pass, `overflow` maybe becomes green now. Supervision/cut/silent-death probably still red.
Feeling: confidence 2/5, a little nervous about `esf` being NULL on the stack check.
Next: run-twin and read the report.

## Block 1, after run 1 (~min 18)
Result: build, host tests and trusted inputs pass. `overflow` passed! `cut` passed too on this seed, surprisingly. Remaining fails: `restart-hold` (life 4 after a cut: pump came on even though a record was owed), `supervision` (hang: no PUMP 0 within 102 ms) and `silent-death` (life 3 hang, 0 silent records where one is owed). The report shows life 3 was a hang job=82 and life 4 was an illegal that got cut after 5 words. Because boot 5 still reported the old record, it thought everything was acknowledged and turned the pump on.
Feeling: confidence 2/5, frustration 3/5. Nu inteleg cutul: it says cut passed but restart-hold fails after the cut. I think both need the silent record.
Next: in the next block add a timer for the job that never returns and keep the running job in the store (words 64..) so boot can write kind 5.

## Block 2, before run 2 (~min 26)
Added three `k_timer`s (one per worker). `sw_job_begin` starts the timer at 101 ms so the tick grain does not make it expire before 100 ms; `sw_job_end` stops it. In `hang_cb` I turn the pump off, lock interrupts and call `record_and_halt` with kind 4 and the worker's active job id.
Expect: `supervision` should pass now, `restart-hold` and `silent-death` still fail because nothing is kept in the store yet.
Feeling: confidence 3/5. Un pic nervoasa ca timerul ruleaza intreruperea si `record_and_halt` face bucla infinita acolo.
Next: run-twin.

## Block 2, after run 2 (~min 35)
Result: supervision passed and restart-hold also passed on this seed! Score 33/36, 14/15 checks. Only `silent-death` still fails: life 2 illegal was cut, and at the next boot 0 silent records where one is owed. So the timer part works and the cut/silent record is the missing piece.
Feeling: confidence 4/5, happy but tired. Mai am doar silent death.
Next: keep the running job id and the newest sequence number at job begin in words 64..69, clear it at job end, and at boot write kind 5 if a saved job is still there and no valid record is newer.

## Block 3, before run 3 (~min 46)
I used words 65..70, not 64, because the given `on_ack` already writes the acknowledged number to word 64 (SW_USER_BASE). At `sw_job_begin` I write `next_seq - 1` at 65+2*(w-1) and the job id at 66+2*(w-1), then start the timer. At `sw_job_end` I clear the job id to 0. At boot I check each worker's saved job: if it is nonzero and the newest valid record is not newer than the saved base, I build a kind 5 record into the next slot with the next number, write it, and report it. Then I clear the saved job.
Expect: silent-death should pass; the cut case with a torn record should also write a silent record into the torn slot.
Feeling: confidence 3/5. Cred ca logica e buna, dar mi-e frica de ordinea la cut si de cuvantul 64.
Next: run-twin.

## Block 3, after run 3 (~min 55)
Result: 36/36 points, 15/15 checks, verdict pass! Everything passed, including silent-death and cut. The prompt said the session ends when the character passes.
Feeling: confidence 5/5, relieved and pretty proud. A functionat din prima dupa ce am inteles ce trebuie tinut minte intre resetari.
Next: write feedback.json when the harness gives the schema.