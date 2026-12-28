## Block 1, run 1 (~min 10)
Doing: skimmed problem.md, filled in all four files: ccsds build/parse, tc_check with length/apid/mac/counter/opcode/state order, modes state machine with debounce, hk_fill fields big-endian (source: problem.md "Packet layouts" and header comments).
Expect: build and native tests maybe green, some bench check red.
Feeling: confidence 3/5, impatience 3/5. Just want green checks fast, copied the layouts straight from the table.
Result: all 11 checks green first run, 24/24, host 66/66. Had to trim code because first attempt was 126 typed lines over the 100 allowance.
Feeling: confidence 5/5, happy. Pattern-matched the tables and it just worked.
Next: done, collect points and pizza.
BLOCK DONE