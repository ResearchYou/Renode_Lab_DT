# Journal of Darius Stan

## Block 1, run 1 (~min 5)
Ran the twin on the starter. Verdict: 5/18 checks, 8/34 points. AUTO_ADDRESS maybe works but no READ_ALL/SNAPSHOT ever, mains never close (precharge times out F6 because pack voltage unknown), no STATUS, no balancing. So the main hole is measurement/control code in bms.c; balance_update is a stub in proto.c.
Feeling: tired but it's like a judge with a detailed verdict, kind of cool.

## Block 1, edit 1 (~min 15)
Doing: read headers and tests; implemented balance_update (rest/taper only, >15 mV to start, stop at <=5 mV, max 2 highest per module, every 1 s).
Expect: host balance tests pass.
Feeling: the C is getting less scary; pointers still weird.
Next: implement PING localize, bms_measure, bms_slot, bms_control, bms_send_balance in bms.c next block.
## Block 2 (~min 25)
Oops, last block got rejected: I typed 43 lines, allowance 40, firmware got restored. Rewrote balance_update more compact (34 lines). Annoying but at least the judge tells me the line count before Run.
## Block 3 (~min 55)
Doing: implemented PING localize (checks reply counter == 1+m), bms_measure (SNAPSHOT, 2 ms, READ_ALL with one retry, apply_records), bms_slot (calls measure + control, tracks missed rounds).
Expect: next block wire bms_control and bms_send_balance, then run host tests and twin.
## Block 4 (~min 82)
Doing: wired bms_control (collect inputs, SoC update, limits/protect updates, 120 ms safe-current hold before opening contactors, balance update, STATUS with flags) and bms_send_balance (SET_BALANCE duration 10 on each 1 s re-eval).
Expect: next block zero the initial limits before first round, then run twin and see how many checks turn green.
## Block 5, run 2 (~min 120)
Doing: zero initial limits until first measurement; now all TODOs filled. Running twin.
Expect: much more green, maybe some timing/protection issues to debug.
## Block 5, run 2 result (~min 125)
17/18 checks, 33/34 points! Only bad-record/F9 left: stale seq didn't show a LIMITS 0/0. The tick and slot are both 100 ms and can race, so the one-slot zero may fall between ticks. Added explicit pdu_send_limits right after limits_update in bms_control (the TODO said from control step too).
## Block 5, run 3 result (~min 132)
PASSED! 18/18 checks, 34/34 points, task 13/13. The explicit LIMITS send from control fixed F9 (bad record at 10.122s re-read +22ms, stale seq zero at 18.932s recovered at 19.024s). Everything else stayed green.
Feeling: tired but hype. Cool sim, way too much text in the statement, but the verdict report is actually useful.
BLOCK DONE

