# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Doing: copied the level-1 skeleton and bolted on the obvious stuff: remember the job id in sw_job_begin/end, per-worker hang timer at 65ms, stack-check reason -> kind 3, and a small marker in user store words 65+ so boot can write a silent record. Pump off before recording.
Expect: build maybe some compiler errors, hopefully baseline checks still pass.
Feeling: confidence 3/5, rushed.
Result: 15/15 checks green, 36/36 points, first try. Build and host tests passed too.
Feeling: confidence 5/5, surprised it was that clean at 2 a.m. The setup in words 65+ worked, hang timer at 65ms left plenty of margin for both healthy jobs and the 100ms limit.
Next: done, take the points and pizza.

BLOCK DONE

