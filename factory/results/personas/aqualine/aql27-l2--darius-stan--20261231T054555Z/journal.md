# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at the checklist and examples. It's C firmware, two stub files `transact.c` and `sched.c`. The rest is "given and complete" so I'll only touch those two. Looks like an online-judge problem: implement the retry loop, submit, read verdict.

Doing: rewrote `mb_transact` with up to 3 attempts, 60 ms sleep between tries, busy retry, and sched_offline/online_again calls (source: problem.md "The transaction").
Expect: retry/timeout tests in test_master go green; schedule tests still red.

Result: `check` ran. test_answer, test_bad_frames, test_busy PASS. test_silence fails only because sched_offline/sched_online_again are still empty. Schedule tests fail as expected. Typing cost 27 min somehow.
Feeling: confidence 3/5, frustration 2/5. The retry part worked first try, but those sched functions are still TODO.
Next: fill in sched_offline/sched_online_again/sched_alarm_changed, then the poll schedule.

BLOCK DONE

## Block 2 (~min 27)
Doing: filled in sched_offline, sched_online_again (set online flag, reset analyzer valid, update alarm bits) and sched_alarm_changed (pull HMI due to now+100 ms) source: problem.md "The schedule".
Expect: test_silence and test_alarm_write go green; poll_table/outage still red until I rewrite sched_due/sched_run.

Result: test_silence now PASS. test_alarm_write still fails all 3 times because the stub sched_due/sched_run ignores due_us, and test_poll_table/test_outage still fail. 21 typed lines this block.
Feeling: confidence 3/5, frustration 2/5. At least the offline/alarm bits part works.
Next: rewrite sched_due/sched_run with real periods and offline probes.

BLOCK DONE

## Block 3 (~min 48)
Doing: replaced stub schedule with real poll table: initialize due times staggered, sched_due returns min due, sched_run picks earliest due item, advances by its period on the grid (skip missed), offline units due at now+500 ms for probes. Source: problem.md "The schedule" + test_master failure messages.
Expect: all test_master tests pass now.

Result: `check` all green — test_master: all pass, test_modbus and test_control pass. 32 typed lines this block.
Feeling: confidence 4/5, frustration 1/5. That actually worked.
Next: submit to the twin and read the verdict.

BLOCK DONE

## Block 4 (~min 80), run 1
Doing: first twin run, no code change.
Expect: most checks green; maybe some timing/safety checks still fail on the real simulated bus.

Result: 47/47 points, all checks PASS on the first twin run. Task progress 11 of 11 checks beyond starter. No code changes needed.
Feeling: confidence 5/5, frustration 1/5. Cool sim, passed first submit.

BLOCK DONE