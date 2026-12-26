# Journal of Ana Georgescu

## Block 1 (~min 0-20)
Read problem.md fully once. Level 3: chain.c and proto.c TODOs 5-7 are already filled; I need TODO 4 (measure/ping/slot), bms_control (TODOs 5-7 wiring), and TODO 8 (balance_update/bms_send_balance).
Realism notes so far: the starter is clean Zephyr 4.4.1; the daisy-chain 200 us/hop forwarding and 100 us UART quantum are plausible for Renode. The 1 virtual second = 1 pack minute compression is not physical but is clearly documented. The biggest API smell: limits_update() zeroes both limits on a single invalid module, so one missing round zeroes rather than "holds"; I'll rely on the in-slot retry for F5/F8 as the spec intends.
Did: implemented balance_update (1 s cadence, 15 mV enter / 5 mV stop, top-2 per module), ping localisation (PING 1..4 with hop 1, expected 1+m, unreachable mask, link_ok), measure (SNAPSHOT, 2 ms gap, READ_ALL retries=1, missing frame mapped to apply_records), slot bookkeeping, send_balance (duration 10, renew every reevaluation, cancel 0 when a bleed was active), and bms_control (SoC dt, limits with valid/age, protect flags with F6 sticky, 120 ms open hold, LIMITS + STATUS + balancing each slot).
Expect: host tests all green; twin should pass most checks, maybe timing details need tuning.
Result: seed 3095450691, phase 53.2 ms: all 18 checks PASS, 34/34. F6 timing 410 ms / retry +202 ms, F5 re-read +24 ms, F4 zero at +192 ms and recovery +19 ms, F7 opened at 35.161 s after 120 ms safe at 35.010 s, SoC 400/400 within ±5%, cell 13 bled 3.00 s. No fix needed.
Mentor realism notes: the twin behaved consistently like a scripted bench, though the 1 s = 1 min compression means the 100 ms control cadence is really 6 pack seconds, so the 120 ms open-hold is only two control slots — students may find that confusing. Biggest student trap: apply_records() marks a missing/stale module invalid immediately, so "hold limits for one missed round" only works because the in-slot READ_ALL retry usually recovers F5/F8; if both attempts failed, a single missing round would already send 0/0. Also the F6 retry timing works only because bms_step runs on the 10 ms tick and pack voltage arrives at the 1.0 s first slot. No hints used.
Feeling: confidence 5/5, frustration 1/5. Clean lab, good fault coverage.
BLOCK DONE

