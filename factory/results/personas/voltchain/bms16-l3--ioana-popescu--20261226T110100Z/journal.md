# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once top to bottom, then chain.h, proto.h, bms.h and the TODO stubs in chain.c/proto.c/bms.c. chain.c already looks finished (CRC, frames, chain master all there), and proto.c has SoC/limits/protect done; only balance_update is empty. bms.c still has TODOs for ping, measure, control, send_balance and slot. I'll run the untouched twin first like hint 1 says, to see the starter baseline.
Feeling: confidence 2/5, a bit overwhelmed by the size of the statement.

## Block 1, after starter run (~min 10)
Starter twin: 5/18 checks pass (score 8/34). Same as problem says mostly: nothing is sent on chain, precharge goes [1,0,1] and never closes mains. Good, build and Renode work 3 min. I also read main.c/bms.c/pdu.c and test_proto.c balancing tests.
Next: implemented balance_update in proto.c (TODO 8): 1 s re-evaluation, only when balance_allowed, keep bleeding cells until within 5 mV, select highest cells >15 mV, max 2 per module. That used all 50 typed lines of this block, so I stop here.
Feeling: confidence 2/5, frustration 2/5 — writing 40 lines took the whole allowance, need to be careful with pace.
Next: bms_measure and bms_slot (TODO 4) and bms_control (TODOs 5-8), then run twin.
BLOCK DONE

## Block 2, before run (~min 45)
Implemented TODO 4: bms_ping_localize PINGs 1..4 with hop=1, marks unreachable and link_ok=false on timeout/error; bms_measure sends SNAPSHOT, sleeps 2 ms, READ_ALL with 1 retry, applies records (or empty answer if timeout so PING runs); bms_slot records freshness/missed_rounds. bms_control still sends 0 limits and no STATUS.
Expect: AUTO_ADDRESS, measure-rate, snapshot-sync and maybe precharge go green; limits-table/status/balancing still red. Run the twin.
Feeling: confidence 2.5/5, nervous about compile warnings.

## Block 3, before run (~min 70)
Wired bms_control partially: collect_inputs, soc_update, limits_update (skipped on a single missing round to hold limits), protect_update (not acting on open request yet), balance_update, bms_limits_send. I fought the typing allowance: compacted lines to exactly 50 typed lines. Still missing in control: open_request 120 ms deferral, STATUS send, and bms_send_balance.
Expect: precharge + limits-table + charge-taper/thermal maybe pass now, STATUS/balancing still fail.
Feeling: frustrated 3/5 — the line counter is strict and my formatting wasted lines.
## Block 3, after run (~min 80)
Result: 12/18 checks, score 22/34. Fixed bad-record, limits-table, charge-taper, thermal. Only 6 fail: precharge/F4/F7 all need STATUS (no STATUS frame yet), status-report, soc-accuracy (no STATUS), balancing (no SET_BALANCE yet). I tried to add STATUS + open deferral + bms_send_balance after the run but went over the 50-line block allowance (85 lines), so I reverted those edits; back to 50 lines. I will re-add them in the next block more compactly.
Feeling: confidence 3.5/5, the end is visible, but frustrated that I forgot to end the block before editing again.
BLOCK DONE

## Block 3 (new), after run (~min 110)
Re-applied STATUS, open deferral and bms_send_balance (38 typed lines) and ran the twin. Every single check passed: 18/18, score 34/34, verdict pass! F6 410 ms, retry +206 ms; F4 0/0 at +292 ms with PING 3 and recovery +38 ms; F7 opened at 35.180 s after current stayed <=50 A; SoC 100% within 5%; cell 13 bled 2.99 s of rest.
Feeling: confidence 5/5, very relieved. The lab was interesting once the pieces fit together, though the typing allowance made me compress my code awkwardly.
BLOCK DONE
## Block 2, after run (~min 65)
Result: built cleanly, twin ran; AUTO_ADDRESS, measure-rate and snapshot-sync now PASS (12/34, 8/18 checks). Precharge still says mains never closed, states [1,0,1] — probably because bms_control sends LIMITS 0/0 and I haven't wired precharge/protection? Actually bms_step is given, maybe precharge fails because F6 happens and retry maybe fails due to timing? Also no STATUS at all, limits-table wrong because 0/0. Expected. Next: bms_control (SoC, limits, protection, STATUS, open deferral) and bms_send_balance.
Feeling: confidence 2/5, still lots to fill in; the report is readable and pinpointed exactly what is missing.
BLOCK DONE