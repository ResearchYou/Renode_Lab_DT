# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Doing: wrote all pure functions from problem.md frames table, and an app that answers requests in the byte ISR, counts pulses in the pulse ISR, and sleeps until the next grid tick in the main thread.
Expect: host tests pass (they did, 20/20) and the twin run should be mostly green.
Result: check green; about to run twin.
Feeling: confidence 3/5, impatience 2/5. Proud of the ISR answer shortcut, not sure the sleep timing lands in the grid window.
Result: run-twin green on everything, 21/21, 10/10 checks, first try. The absolute-tick sleep plus ISR handling did the trick.
Feeling: confidence 5/5, very pleased. Fast loop, one run and done.
Next: write feedback.

BLOCK DONE

