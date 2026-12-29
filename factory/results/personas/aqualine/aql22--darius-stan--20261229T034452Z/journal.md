# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem, mostly the task and worked example (source: problem.md). It's like four Python functions. Wrote all four in control.c from the rules; mostly straightforward if/else and a PI with static vars. Hope I did not mess up the timing stuff (interlock 2s, anti-windup). Next: run `check` to see if it compiles and the smoke tests pass.

## Block 1, check 1 (~min 51)
First check refused: 84 typed lines over the 60 limit. Compacted the C to fewer lines (still ugly, like golfed Python). Check now passes all smoke tests. Feeling: confidence 3/5, annoyed that formatting counted as typing. Next: run the twin and read the verdict like a Codeforces submission.

## Block 1, run 1 (~min 55)
Submitted. Result: 47 of 47, all checks PASS on the first run. Chlorine settled at 79 mean in 21.0..24.5 s, same as target 80, antiwindup 35, interlock reopen 28.43 s. Feeling: confidence 5/5, surprised and happy — C was not that scary, the rules were basically if-statements and the worked example was the whole PI. Next: done, nothing to change. BLOCK DONE