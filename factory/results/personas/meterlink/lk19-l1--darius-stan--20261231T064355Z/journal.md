# Journal of Darius Stan

## Block 1, start (min 0)
Skimmed problem.md, mostly looking at examples E1-E5. It's frames between 7e flags with CRC. I know Python so CRC loop I can copy from the spec. First target is the host tests (`host-tests` check) since they only test the frame file.
Doing: writing ml_fcs, ml_build, ml_rx_byte in firmware/src/ml_frame.c from E1-E5.
Expect: host-tests green.
Feeling: confidence 2/5, frustration 1/5. The C header with `struct` and pointers is weird but examples are clear enough.
Next: run `check` to see the sample tests.
Result: host tests all 3 passed (ml_fcs, ml_build, ml_rx_byte). Check said I typed 40 lines so this block costs 40 minutes. Oops, the codec took a full block's budget.
Feeling: confidence 3/5, frustration 2/5. Ok the pure functions are green but I still don't really get how meterlink.c should use them.
Next: write ml_run for connect/refuse/reads.

## Block 2 (min 40)
Doing: wrote ml_run: connect -> accepted, disconnect -> accepted, otherwise refused; in connection take info frames, reassemble request, read register, send answer; repeat frame -> RR; 2s timeout closes. Compressed lines to fit 40 allowance.
Expect: build, host-tests, connect, reads, maybe split/sequence green. Some risk my C has a compile error.
Feeling: confidence 2/5, frustration 2/5. Lots of protocol words (R, S, modulo 8) I'm guessing from examples.
Next: run-twin.
Result: first run-twin passed everything! 27/27, all 12 checks green. The compressed 38-line version built and all host cases (392) passed.
Feeling: confidence 5/5, frustration 1/5. Nice, like getting AC on first submit. The examples were enough, the hardware part never really showed up in code.
Next: nothing, lab passed. The text was long but skipping to examples worked.

BLOCK DONE