# Journal of Darius Stan

## Block 1 (~min 0-30)
Read problem.md quickly, mostly examples and checks table. Level 1 files are already given, so I only touch watch.c/watch_pure.c. I started adding job tracking in sw_job_begin/sw_job_end, storing job id, baseline sequence and an active marker in words 68+ so it survives reset.
Feeling: confidence 2/5, tired already. C pointers still look weird but watch.c has examples to copy.
Next: overflow handler and silent record at boot.
BLOCK DONE

## Block 2 (~min 30-61)
Doing: killed the active job marker in the fatal handler, mapped stack-check reason to kind 3 (OVERFLOW), and at boot I scan the active markers and write a kind 5 silent record if there is no newer valid record.
Expect: overflow records kind 3 with the job id, silent death record at next boot.
Feeling: confidence 2/5. The handler code is copy-paste from level 1, but the timing of store writes looks scary (523 us each, 9 words is ~5 ms).
Next: add supervisor that catches a job that never returns after ~60 ms; then run.
BLOCK DONE

## Block 3, run 1 (~min 61+)
Doing: added supervisor thread, timeout 60 ms (120 ticks), writes kind 4 HANG then halts. Starting supervisor in sw_app_start.
Expect: build maybe fails on my C, otherwise overflow/supervision/silent checks should move.
Feeling: confidence 2/5, nervous to hit Run.
Result: run 1 built and passed 14/15, score 33/36. Only silent-death failed at the cut life: I cleared the active job marker in the fatal handler, so after the cut tore the record the boot did not know a job was still owed a silent record.
Doing (fix): removed the early store clear from the fatal handler and supervisor; let boot clear it after checking. Deletion was free, still 24 typed lines this block.
Result: run 2 passed everything, 36/36, verdict pass.
Feeling: confidence 5/5, actually surprised it worked. Cool sim.
BLOCK DONE