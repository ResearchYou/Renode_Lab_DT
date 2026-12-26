# Ana Georgescu — think-aloud journal

## Block 1, starter run (~min 2)
Read the whole problem statement once. This is a Zephyr/nRF52-style DAQ chain, nothing exotic except the emulated links.
Ran the untouched starter to see the report format: 3/18 checks, score 6/34, almost everything "not reached" because there are no frames and no contactor actions. Expected for an empty skeleton.
Feeling: confidence 4/5, curiosity 2/5 — the code in proto.c already looks complete, only chain.c TODOs 1-2 and bms.c startup/precharge are stubbed. Noted that fact; if proto.c is really given, this is an easier variant than the statement implies.

## Block 1, run 2 (~min 25)
Doing: implemented CRC-16/CCITT-FALSE, frame_build/parse/error, record decode, chain_transact with per-hop timeout and retries, chain_auto_address in chain.c (source: problem.md "The chain protocol" and chain.h comments). Implemented bms_startup (auto-address + PING 1..4) and bms_step precharge state machine: CONTACTORS 1 at 0.6 s, 400 ms timeout, OFF, 200 ms gap, one retry, then RUN then RUN_PRECHARGE_OPEN (source: problem.md TODO 3 and fault F6).
Expect: auto-address, measure-rate, limits-rate and precharge should go green; the rest of the control path (already written in bms.c/proto.c) should start producing data.
Feeling: confidence 3/5, slightly annoyed at typing budget — the edit was long and put me at 141/160 typed lines, 35 session minutes this block.

## Block 1, run 2 result (~min 33)
Result: all 18 checks passed, score 34/34, exit 0. Precharge F6 timing 405 ms / +203 ms retry, F4 comms-loss limits 0/0 in 292 ms, F5 re-read +24 ms, F7 mains opened after the 120 ms safe window, balancing bled cell 13 for 3.00 s of the rest window. SoC 400/400 within ±5 %.
Feeling: confidence 5/5, satisfaction high. For a mentor review: the starter is not actually all TODOs — proto.c was already fully implemented here (TODOs 5-8 comments present but functions complete), and only chain.c TODOs 1-2 plus bms_startup/bms_step were missing. Be aware of that if grading effort or calibrating student time. The terminal in this workspace only accepted run-twin/hint/typing-left, not the `cd firmware/tests && make && ./test_bms` host gate described in problem.md, so I never got the fast host-test feedback; that is a lab UX gap. Renode virtual timing looked plausible for a 115.2 kbaud daisy chain; 100 ms slots and 200 us/hop forwarding behaved consistently. What students will struggle with: the distinction between a missing round (hold limits one slot) and a stale seq (zero limits immediately), and the exact 400/200 ms F6 timing on a 10 ms tick.

BLOCK DONE