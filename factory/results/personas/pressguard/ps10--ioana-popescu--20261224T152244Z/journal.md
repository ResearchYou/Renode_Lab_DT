# Journal of Ioana Popescu

## Block 1, start (~min 0)
Sat down in the lab, partner is sick so I'm alone. Read the problem statement once and ran the starter with run-twin. It boots but almost everything fails: native suite pass=37 fail=111 (CRC functions return 0), no STATUS lines, no strokes. The report says start with TODO 1 (pg_codec.c) and then supervision, inputs, two-hand, stroke, scan, valve monitor, cross-monitor. I read all the fixed headers and the sample test file. The structs tell me what state each module owns.
Feeling: nervous 3/5, a bit overwhelmed by the size of the spec. I don't know CRC at all, but the problem gives the polynomials and check values, so I'll copy the textbook loop from the spec's description.

Next: implement pg_codec.c first (CRC-16, CRC-32 with connection id, frame and PDU packing/checks, pg_classify).

## Block 1, check and run (~min 30)
Doing: wrote all eight modules (pg_codec, supervision, inputs, twohand, stroke, valvemon, crossmon, scan) in one go instead of pacing myself. I copied the CRC loop shape from the spec and worked through the struct fields in each header.
Result: `check` compiled with no warnings and all 24 sample tests PASS (SUMMARY pass=24 fail=0). I was happy about that, but then `run-twin` refused to start: it says I typed 1013 changed lines this block, about 800 minutes of typing, and used up the 480-minute hard limit, so there is no time left for a twin run. Of — I should have written one module per block.
Feeling: confidence 4/5 in the sample tests, frustration 4/5 at the time accounting. I have not seen the twin yet, only the starter run (pass=37 fail=111).
Next: if there is a next block, run the twin and read which of the 15 checks fail.

BLOCK DONE