# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Doing: starter had TODO pure functions and the level 1 job loop. Filled in release_owed as mode_period != 0 && period*n divisible by mode_period, and window_push keeping entries within now-window. In sched.c added budget cut at budget_steps, immediate overrun report, miss report when done after deadline, and emergency flag in the command ISR.
Expect: host tests green, then runner checks reveal what else is wrong.
Result: check passed all pure cases. Twin run next.
Feeling: confidence 2/5, urgency 3/5. No idea about the spinning step thing yet.

## Block 1, run 2 (~min 27)
Doing: run 1 got 21/34; only failure is job 3 release 20 never finishes, 0 steps, 119 asked. Added a priority-0 watchdog reading per-thread execution_cycles every tick; if one step burns budget_steps*step_us it aborts that job thread, reports overrun and restarts at next release. So blocked/sleeping steps don't count CPU.
Expect: stuck release gets cut and reported, rest of job 3 grid resumes.
Result: 34/34 all checks pass on both seeds. The watchdog with runtime stats was the key; everything else (budget cut, emergency window, miss report) was already green.
Feeling: confidence 5/5, relief 4/5. A bit annoyed it took 89 typed lines in one block (35.6 min charged) and the report only names one failure per check, so I had to guess the spin case from the 0-steps message.
BLOCK DONE