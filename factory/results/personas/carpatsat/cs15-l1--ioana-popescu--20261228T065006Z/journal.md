# Journal of Ioana Popescu

## Block 1, before run 1 (~min 10)
Read the problem statement and the headers. It is a lot of fields but the four functions are described clearly. I wrote all four C files in one go: CCSDS header packing/parsing, the telecommand checks in order, the mode machine and switch table, and the housekeeping fields. I am not completely sure about the CCSDS length field (data bytes minus one) so I set it to n for service+n bytes. I used the given hmac_sha256 and compared the first 8 bytes. Expect: build maybe OK, possibly some host-test surprise in modes or CCSDS.
Feeling: confidence 2/5, anxiety 3/5. Nu stiu if I got every endianness right.
Next: run-twin.
Update: I typed too much at once (133 lines) so run-twin refused to start. I reverted telecommand.c and modes.c back to the starter for now to stay under the block limit; I'll write them in the next block. This block only ccsds.c and housekeeping.c are implemented.
Result: build passes, host suite 24/66 (expected since tc and modes are still stubs). CCSDS and HK likely mostly right.
Feeling: confidence 2/5, frustration 2/5 about the typing allowance. Next block: write telecommand.c and modes.c carefully, then rerun.
## Block 2, before run 2 (~min 43)
Wrote telecommand.c: length field must be 13 and n 20, APID mask 0x7FF, HMAC first 8 bytes, counter window 1..64 via unsigned diff, opcode <=2, SET_MODE requires arg 1, SAFE, soc >=110. Update last_counter on 0,5,6. Modes.c still stub for this run.
Expect: tc host tests should pass now, modes tests still fail.
Feeling: confidence 3/5. At least the counter window unsigned diff feels right.
Next: run-twin, then modes next block.
Result: 49/66, all remaining failures are modes tests. Telecommand seems fully right now (all tc cases pass).
Feeling: confidence 3/5, relieved about tc. Next block: modes.c.

## Block 3, before run 3 (~min 72)
Wrote modes.c. SAFE trip on eps_new with soc < 80; leave SAFE only on leave_safe; rate counts only on rate_new; calm >=10 goes NOMINAL, fast >=3 goes DETUMBLE; reset counts on mode change. Switch table implemented.
Expect: host suite 66/66, then the bench checks finally run.
Feeling: confidence 3/5. Not sure about if a rate report arrives during SAFE whether counters should accumulate, but entering/leaving clears them.
Next: run-twin.
Result: ALL PASS! 66/66 host cases and 24/24 checks, verdict pass on run 3 (seed 162375482). Every bench check green on the first full run.
Feeling: confidence 5/5, very relieved. The main obstacle was just the typing limit in block 1, the actual logic was straightforward once I followed the statement section by section.
Next: done, session passed.
BLOCK DONE