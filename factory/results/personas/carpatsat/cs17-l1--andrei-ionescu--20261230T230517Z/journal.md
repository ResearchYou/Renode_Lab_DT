# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 10)
Read the starter files first, then skimmed the problem statement for the packet layouts and the check order (source: problem.md). Zephyr code looks like normal C, the modules are just plain functions called from main.c — the bench wrapper is already given, so I only fill in the four empty files.
Wrote all four modules in one go: CCSDS header build/parse, tc_check with length/APID/MAC/counter/opcode/state order, the mode machine with 10 calm / 3 fast debounce, and hk_fill.
Expect: build and native tests green, bench mostly green; maybe some edge case in tc_check or R3 that is worse.
Feeling: confidence 4/5, frustration 1/5. Not going to ask a TA for hints unless I really get stuck — this is straightforward protocol code.

## Block 1, run 1 (~min 37)
Result: build green, host suite 64/66. Only failure: tc-bad-opcode expected last accepted counter 41104, got 41103. My bug: for an authentic fresh command with bad opcode (code 5) I returned TC_BAD_OPCODE before updating s->last_counter. Problem says codes 0, 5 and 6 all spend the counter.
Fix: set s->last_counter = counter before returning TC_BAD_OPCODE.
Expect: host suite 66/66 and the bench checks to run.
Feeling: confidence 4/5, frustration 2/5. Annoying typo but caught by the host tests, took a chunk of the block typing all four files at once. Next time I should build in smaller steps; 128 lines this block already costs 37 minutes.

## Block 1, run 2 (~min 39)
Result: host suite 66/66, all 11 checks green, 24/24 points, 9/9 task checks, verdict pass. Renode reached 55.336 s; worst HK jitter 19 ms, worst R3 age 83 ms, worst ACK 57 ms, SAFE trip 23 ms, R10 23 ms, no wrong packets, bus clean.
Done already. Straightforward lab if you know CCSDS headers and HMAC; Zephyr itself barely got in the way because main.c and bench.c were given. The only thing that bit me was the "codes 5 and 6 spend the counter" detail — my first instinct was that a bad opcode command is rejected before touching state, which is wrong per the spec.
Feeling: confidence 5/5, satisfaction high. Would have liked level 2 (record/fault/planner) but level 1 stops here.
BLOCK DONE

