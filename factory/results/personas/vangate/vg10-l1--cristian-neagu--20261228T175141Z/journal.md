# Journal of Cristian Neagu

## Block 1, run 1 (~min 12)
Doing: read problem.md and the TODO stubs, pasted in all of level 1 at once: E2E validate (DLC/CRC/counter), cluster struct/build with rounding + PackPower + 30 ms timeout + 2-good-frame recovery, doors 0x210 with counter/CRC, on_body 0x310->0x210 on change, and UDS 10 01/03, 22 F1 95, unknown DID 0x31.
Expect: build + native tests green; maybe some tiny check on rounding or timeout in the shift.
Result: about to run.
Feeling: confidence 3/5, energy 4/5. It's 2 a.m., mostly copy-paste pattern matching, might have an off-by-one somewhere.
Result: typed too much at first (128 lines), had to pull doors and UDS back out to fit the 100-line allowance. Ran: build and host tests: 125/151. E2E and cluster all green! Only doors (still TODO) and UDS (still TODO) fail on host, so the shift checks didn't run.
Feeling: confidence 4/5, frustration 2/5. Annoying that I had to undo work just to press Run, but E2E and cluster passed first try.
Next: paste doors and UDS back in next block and rerun.

## Block 2, run 2 (~min 40)
Doing: pasted doors (gw_doors_set/next_frame), on_body 0x310 handler, and UDS 10 01/03, 22 F1 95, unknown DID 0x31 back in. Same code I already wrote in block 1.
Expect: host tests 151/151 now, shift checks run.
Result: about to run.
Feeling: confidence 4/5, energy 3/5. Tired, but this is just re-pasting.
Result: PASS 23/23, 14/14 checks, 12/12 task! Host tests 151/151, all shift checks green on first full run. Door delay 67 us, UDS latency 305 us, 600 frames of 0x300 in 30 s.
Feeling: confidence 5/5, energy 3/5. Happy, leaderboard points secured. Honestly not 100% sure why everything worked first try after the host tests passed, but I'll take it.
Next: done.

BLOCK DONE