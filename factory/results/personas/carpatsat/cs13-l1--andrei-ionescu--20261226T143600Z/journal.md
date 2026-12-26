# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0-33)
Doing: read main/headers/starter first, then skimmed problem.md. Filled all four stub files at once: CCSDS build/parse with 14-bit wrap, tc_check in the stated order (length, APID, HMAC first 8 bytes, window +1..+64, opcode, SET_MODE state), mode machine with debounce counts and switch table, HK layout big-endian.
Expect: host suite green, bench mostly green; maybe some subtle host-test mismatch on headers/counters.
Feeling: confidence 4/5, frustration 2/5. 117 typed lines in one block so I already burned 33 minutes — pace is tight for a build+run.
Next: run-twin.

## Block 1, after run 1 (~min 33)
Result: everything green on the first run, 24/24, 11/11 checks, 66/66 host cases. Seed 1662005814.
Feeling: confidence 5/5, frustration 1/5. Wrote it by the spec and it just worked. Slight annoyance: the twin sat busy 13 minutes and the run itself took ~71 s of emulator time, and typing 117 lines cost 33 minutes for what felt like 10 minutes of work. No need for hints, and I still don't know Zephyr beyond the given main.c — this was pure C.
Next: done; passed.
BLOCK DONE

