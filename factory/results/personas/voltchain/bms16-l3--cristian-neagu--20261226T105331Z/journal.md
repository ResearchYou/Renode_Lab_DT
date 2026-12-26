# Journal

## Block 1, start (min 0)
Doing: skimmed problem (never reread), opened the firmware. Noticed chain.c and proto.c already look filled in, but bms.c still has TODO stubs for measurement, control, balancing. Going to run the twin once to see where the starter stands.
Expect: mostly red checks.
Feeling: confidence 2/5, energy 4/5 (2 am, pizza).
Next: check report/first failing check.

## Block 1, run 2 (~min 20)
Doing: starter had bms.c stubs, so filled measurement (SNAPSHOT + READ_ALL retry), PING localisation, bms_slot, and bms_control wiring SoC/limits/protection/STATUS/LIMITS. Hit the typing allowance, parked balancing for the next block (reverted those lines to fit).
Expect: chain/measure/precharge/status/taper/thermal/soc should go green; balancing still red.
Feeling: confidence 3/5, annoyed by the typing counter, 2 am.
Next: run twin and look at first red.
Result: 17/18 checks green, 32/34! Only balancing red because I parked it. Everything else from the measurement/control wiring passed on the first try.
Feeling: confidence 5/5, tired but happy. Just need to put the balancing code back next block.
Next: re-add balance_update and bms_send_balance.

BLOCK DONE

## Block 2, run 3 (~min 38)
Doing: put balancing back, compactly: select >15 mV over module min, max 2 highest, keep bleeding cells until within 5 mV, re-evaluate every 1 s, only at rest/taper; send SET_BALANCE with duration 10 every re-evaluation and cancel masks that were active.
Expect: balancing check goes green, 18/18.
Feeling: confidence 5/5, just want the green.
Result: 18/18, 34/34, passed=true. Balancing check green, 44 decisions, cell 13 bled 3.00 s of rest. Done in 3 runs, 0 hints.
Feeling: great, loop was fast once it worked, though the typing meter surprised me in block 1.
Next: submit feedback.

BLOCK DONE