# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md and the module headers, then wrote inputs.c: equivalent pairs (ESTOP/OSSD), antivalent two-hand pairs, 50 ms discrepancy latch, open-then-closed clearing on RESET falling edge, stop_now. Tried to write scan.c too but the typing allowance cut me off at 100 lines, so I reverted scan.c for the next block.
Check: inputs tests pass (PASS inputs resting state clear / does not stop / discrepancy 51 ms fault). 5 fails are all stroke/scan because pg_scan is still the stub, plus scan crossmon and scan valve monitor. 19 pass, 5 fail.
Feeling: confident 4/5, annoyed the line limit made this block cost 39.6 min. Next block: write pg_scan in scan.c properly, re-run check then twin.
BLOCK DONE

## Block 2, before run 1 (~min 60)
Wrote pg_scan() in scan.c: watchdog poll, inputs/two-hand update, reset falling edge to inputs/sup/valvemon/crossmon, valve monitor armed only after spool closed or down command, ignore two-hand start while partner XSTATE says LOCKOUT/SAFE, feed stroke, form output word, call cross-monitor compare. check now passes all 24 sample tests (SUMMARY pass=24 fail=0).
Expect: native-suite green; not sure about all 17 twin checks on first try, especially valve/partner/reintegration timing.
Feeling: good 4/5, line budget ok this block (43 lines). Running twin now.
Result: twin PASS all 17/17, 100/100, native suite 167 passed 0 failed, run-completes yes. Checked nothing else, done.
Feeling: great 5/5. Pretty fast loop: sample suite caught my scan stub issues immediately, first twin run was fully green. Only annoyance was the typing budget cut my first block at 100 lines so the block cost 39.6 minutes.
Next: done, collect leaderboard points.
BLOCK DONE

