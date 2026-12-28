# Journal of Ioana Popescu

## Block 1, run 1 (~min 20)
Doing: read problem.md section by section. Level 1 code already passes, so I added the job hooks (remember the job id per worker) and handled reason K_ERR_STACK_CHK_FAIL as kind 3 overflow with zero pc/lr/code/context (source: problem.md R9 and "Where to start"). Also changed the normal fault job field to the real job id.
Expect: build and level 1 checks still pass, overflow check goes green; supervision, cut and silent-death should still fail because not implemented yet.
Result: overflow PASSED, cut PASSED (I did not even touch cut yet), but restart-hold FAILED on life 9 panic, supervision FAILED (no PUMP 0 for hang), silent-death FAILED (4 lives owe a silent record, one is life 2 illegal_i). I am confused why restart-hold broke just from changing the job id field.
Feeling: confidence 2/5, frustration 2/5. Overflow works, but I do not understand the restart-hold failure and why a silent record is owed after illegal_i.
Next: add supervision timer for hang, then persistent job-begin marker in store for silent/cut.
BLOCK DONE

## Block 2, run 2 (~min 20)
Doing: added a per-worker k_timer started in sw_job_begin and stopped in sw_job_end, 60 ms one-shot (source: problem.md R10/R11: healthy up to 36 ms, hung limit 100 ms, record takes time). On expiry, turn pump off and record kind 4 with job id and zero pc/lr/code/context.
Expect: supervision check passes, no healthy job taken for hung. Other failures as before.
Result: supervision PASSED, restart-hold PASSED too (different seed? or timing). Only silent-death still fails, now at boot 2 (the life after the silent death in life 1). I think the evidence "life 2" is the boot after life1 silent; the check locator points at the next fault.
Feeling: confidence 4/5, relieved that supervision worked; still nervous about the store words for silent death.
Next: store a job-begin marker in words 65..67 and write the kind 5 record at boot before the report.
BLOCK DONE

## Block 3, run 3 (~min 40)
Doing: packed (newest seq << 8) | job id into store word 64+w on sw_job_begin, clear it on sw_job_end. At boot, if a marker is set and newest record seq <= stored seq, build a kind 5 silent record into sw_next_slot and report it; then clear old markers. (source: problem.md "The silent death" and example record)
Expect: silent-death check passes, hopefully all 15 checks green. Also checking cut still passes because torn record leaves marker and seq <= stored.
Result: ALL 15 checks PASSED, 36/36 points, verdict pass. Cut also stayed green. I am surprised and happy it worked on the first try after understanding the boot report numbering.
Feeling: confidence 5/5, very relieved. The store marker packing was the trickiest part.
Next: nothing left, session passed.
BLOCK DONE

