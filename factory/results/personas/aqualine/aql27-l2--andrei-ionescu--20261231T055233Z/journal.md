# Journal of Andrei Ionescu

## Block 1 (~min 0-31)
Read the starter code first: transact.c and sched.c are the only stubs, control.c and actions.c already do the work (source: firmware/src/*). Skimmed problem.md after the code; the checklist says mb_transact and sched.c are the job.

Wrote the whole transaction and scheduler in one go instead of one piece at a time:
- mb_transact: 50 ms reply window, up to 3 requests, 60 ms between failed tries, busy handled separately with 50 ms pause and not counted in the 3; good answer calls sched_online_again, third failure calls sched_offline.
- sched: fixed-phase due table (tank 200 ms, analyzer 200 ms, VFD 500 ms, dose 1 s, HMI 1 s with staggered phases), advance by period from the old due and skip missed slots, offline units fall back to 1 s probes, sched_alarm_changed makes the HMI due immediately, analyzer valid cleared on offline/online transitions.

Ran the host `check` instead of a twin run: test_modbus, test_control and every test_master case pass (including busy, silence, poll table, alarm write, outage).
Feeling: confidence 4/5, satisfaction 4/5. Straightforward once the paper rules were translated to code; I wrote 109 lines this block, which is over my 70-line pace and cost me extra time.
Next: twin run to see the real bus timing and the fault scenarios.

BLOCK DONE

## Block 2, run 1 (~min 31)
Doing: running the twin with the transaction and schedule implemented; host tests already pass.
Expect: the bus polls and offline detection work; likely timing eases are okay but I want to see the real report before believing it.
Result: 47 of 47 points, all checks green on the first twin run. 535 requests, 0 bad CRC, 18.2 % bus use, poll period p95 200/210 ms, analyzer offline bit after 454 ms, probe wait 777 ms, F1 re-poll 63 ms, F3 busy retried at 50 ms, F5 resync 63 ms, heartbeat 38 beats mean 0.77 s. The timing margins are comfortable.
Feeling: confidence 5/5, satisfaction 5/5. The scheduler grid and the 50/60 ms retry spacing did exactly what the paper rules predicted.
Next: nothing left to fix; write feedback.

BLOCK DONE