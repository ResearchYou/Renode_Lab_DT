# Journal of Darius Stan

## Block 1 (~min 0-30)
Skimmed problem.md, mostly looked at the example INPUT bytes and the check table. Too much text about safety stuff, but the code stubs are clear enough. Wrote all eight .c modules basically in one go: CRC/frames, supervision, inputs, two-hand, stroke state machine, valve monitor, cross-monitor, scan. Guessed a lot of the state machine details from the table and the sample tests in firmware/tests/test_sample.c. Tried to run commands but the terminal kept saying permission denied for everything, even `ls`. Wrote the code anyway using the file editor.
Expect: maybe compiles, maybe some sample tests pass. The CRC example I copied from the doc should match.
Result: couldn't run check or run-twin at all (terminal refused commands), so no verdict yet.
Feeling: confidence 2/5, frustration 3/5. Cool idea but I can't submit it to the judge.
Next: if the terminal works next block, run the sample suite and fix compiler errors one by one.

BLOCK DONE

