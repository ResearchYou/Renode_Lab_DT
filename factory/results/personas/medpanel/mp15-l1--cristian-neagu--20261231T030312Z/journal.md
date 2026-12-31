# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down at 2am, hackathon. Read problem.md once, scanned the examples, did not reread. Plan: fill in the five pure functions from the examples, then a simple 5 ms poll loop that writes both display rows, debounces push with mp_debounce_step, decodes encoder with mp_decode_step. Didn't touch given files. Typed both src files in one go.
Expect: host-tests green, probably build/run-completes green; encoder bounce might bite.
Feeling: confidence 4/5, hurry 4/5.
Result: check first refused, over 100-line allowance (112). Compressed both files, then 21/21 host tests pass. Cost 30 min.
Feeling: annoyed at line counter, confidence 4/5, tired 3/5.
Result: twin run 1: build/host/trusted/run-completes green, all panel checks red. panel.log shows every D line ends with '?' — my snprintf buffer is 24 so the NUL overwrote the last character. Classic off-by-one, 2am. Changed row0/row1/last0/last1 to 25 bytes.
Feeling: dumb mistake, confidence 4/5, frustration 2/5.
Result: twin run 2: all 9 checks green, 17/17, passed. Encoder bounce didn't hurt at 5 ms polling.
Feeling: relief, confidence 5/5, tired 4/5.
Note: the line counter refused my first `check` over the 100-line allowance and cost 30 min for 75 lines; noisy. Also the 24-byte snprintf buffer gotcha was on me. 2 runs, 0 hints.
BLOCK DONE

