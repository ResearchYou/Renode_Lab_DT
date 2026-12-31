# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 12)
Read the starter code first, then skimmed problem.md. Level 1 (watch_pure.c and watch.c) looks basically done; hooks are empty. I added per-worker job tracking in RAM, a 60 ms k_timer per worker to catch hangs as kind 4, mapped K_ERR_STACK_CHK_FAIL to kind 3, and persisted (begin_seq << 8 | job_id) per worker in store words 68..70 (word 64 is the given ack word!). At boot, an unfinished job whose begin seq is not older than the newest valid record gets a kind 5 silent record written before the boot report.
Feeling: confidence 3/5. The timing worries me: 9 store writes at ~523 us is 4.7 ms and the overflow limit says 3000 us. Zephyr APIs are new to me (k_timer, K_ERR_STACK_CHK_FAIL), no CubeMX here.
Next: run-twin and look at bench.log INJECT lines and overflow timestamps.

## Block 1, after run 1 (~min 16)
Result: 15/15 checks, 36/36 points, pass on the first run. All level-1 and level-2 checks green including overflow, supervision, cut and silent-death. Zephyr k_timer and k_timer_start worked as expected; K_ERR_STACK_CHK_FAIL mapped correctly. The 4.7 ms write worry was unfounded in practice (the check passed in the run's timing).
Feeling: confidence 5/5, very satisfied, maybe a bit surprised it worked first try. This would go on the CV after a bit more Zephyr practice.
Next: nothing needed, session solved. BLOCK DONE

