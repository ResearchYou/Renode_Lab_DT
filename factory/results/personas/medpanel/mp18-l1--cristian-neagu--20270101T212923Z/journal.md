# Journal of Cristian Neagu

## Block 1, run 1 (~min 5)
Doing: wrote all five pure functions from the problem statement tables (source: problem.md "The pure functions" / E1 / E2) and a 10 ms poll loop in mp_app that decodes AB, debounces push with mp_debounce_step, updates rate/step, writes two 24-char rows only on change (source: problem.md "The display", "The rules").
Expect: build, host-tests, run-completes, status, alarm, priority green; maybe encoder/step bounce issues.
Feeling: confidence 3/5, frustration 1/5. Not used to Zephyr/Renode but it's just C and a loop.
Result: 17/17, all 9 checks green on run 1. No red checks to chase. The 10 ms poll plus debounce worked; display change caching kept the log quiet.
Feeling: confidence 5/5, frustration 1/5. That was fast, leaderboard points secured. Just looping and reading the tables carefully paid off.
Next: done.

BLOCK DONE

