# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the statement, saw the level 2 stuff: overflow, hang, cut, silent death. There is already a working level 1 solution in watch.c and watch_pure.c. The only empty functions are sw_job_begin and sw_job_end. Let me just run it first to see what the verdict looks like.

## Block 1, run 2 (~min 40)
Doing: filled in the two job hooks and a supervisor thread. I keep the current job id per worker, write two bytes-ish (job + sequence) into store word 65..67 so after a reset I can tell if a job started and never ended, and if no newer record exists I write kind 5 before the boot frame. The supervisor checks 60 ms and writes kind 4 for hangs. Fatal handler now maps stack check fail to kind 3 and uses the real job id instead of the worker number.
Expect: record-content and supervision and silent-death hopefully green.
Feeling: confident 3/5, a bit worried the store writes in job_end are slow.
Result: all 15 checks green, 36/36, pass. The seed was random and it still passed. Nice, submitted and accepted first try like a Codeforces AC.
Feeling: 5/5 happy, relieved. Too much text in the statement but the simulator is cool.
Next: done, time to go home.

BLOCK DONE

