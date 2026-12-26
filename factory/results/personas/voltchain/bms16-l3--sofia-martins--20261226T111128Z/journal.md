# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and the firmware. I write down what I understand before touching code.

Undefined/confusing abbreviations I had to look up in the glossary: BMU, CMU, PDU, p95, SoC, OCV,
RC pair, latch, stale/missing round, "pack minute" (1 virtual second = 1 pack minute = 60 pack
seconds). Also "0.1 pack minute" for the balance duration is not something I would guess; the
glossary explains it and `SET_BALANCE` duration 10 units = 1 s of virtual run.

Math notes:
- Coulomb counting per 100 ms slot: dSoC = -(I_da/10 A) * (60 * 0.1 s) / (3600 * C_Ah)
  = -(I_da/10) * (0.1/60) / C = -I_da * 0.0001667 / C for dt=100 ms? Let me redo with the
  comment in proto.c: `ah = (current_da/10) * (dt_ms/1000) / 60`. For dt=100 ms, 1 A for
  0.1 virtual s = 6 pack seconds = 6/3600 Ah. Yes matches the given soc_update. Cell 6 uses
  10 Ah instead of 20 Ah, so twice the movement.
- Charge table: vmax >= 4150 -> 6 A, >=4180 -> 2 A, >=4200 -> 0 A; below 4150 -> 12 A.
  Latch holds the smallest until 0 A ends the charge and the table is back to 12 A.
- Discharge table already implemented in proto.c, plus temperature derating 50-60 degC.
- Balancing: my TODO 8. Selection is on reported mV; module minimum; new cells only if strictly
  more than 15 mV above minimum (the test uses exactly 15 mV -> not bled, 16 mV -> bled); an
  already bleeding cell stays while > 5 mV above minimum; max 2 cells per module, highest mV
  first. Re-evaluate at most once per 1000 ms.

I see that at "level 3" chain.c and most of proto.c are already filled in for me. I must write:
`balance_update` in proto.c, and `bms_ping_localize`, `bms_measure`, `bms_slot`, `bms_control`,
`bms_send_balance` in bms.c. Starting with the pure function `balance_update` because the host
tests cover it.

One ambiguity I note: problem.md says "PING modules 1..4 with hop counter 1" but the given
startup code sends hop=0 and the host test fake answers payload+addr, so hop=0 gives the
module number as the hop count. I will use hop=0 to match the starter.

I also note: the brief says the host test command is `check`, but the terminal answered "This
lab has no quick check; use run-twin." So I will use run-twin for checking.

## Block 1, edit (~min 20)
Doing: filled `balance_update` in proto.c with the selection rule above (keep bleeding cells
above min+5 mV, add highest cells above min+15 mV up to 2 per module, re-evaluate only every
1000 ms, clear masks when `balance_allowed` is false). Source for the rules: problem.md
"8. Balancing" and the host tests in test_proto.c.
Expect: not run yet; the host tests would check boundary 15 mV, two-per-module, stop band and
discharge clearing.
Result: typing-left says 49 lines typed this block, more than the 30-line pace (32.7 min).
Feeling: confidence 4/5 on balance_update, frustration 2/5 because `check` is not available
and I cannot run the host test command in this terminal.
Next: write the measurement and PING functions in bms.c, then run the twin once to see a report.

## Block 2, before edit (~min 40)
Doing: `bms_ping_localize` (PING addresses 1..4 with hop=0, record unreachable bits,
link_ok = all reachable) and `bms_measure` (SNAPSHOT, sleep 2 ms, READ_ALL with one retry
through `chain_transact`; if both attempts fail pass an empty frame to `apply_records` so the
modules age and the missing round is flagged). Source: problem.md TODO 4 and the starter
comments.
Expect: compiles and builds; still no limits/STATUS until bms_control is written.
Result: edits applied (23 typed lines, 20 min block). Not run yet.
Feeling: confidence 3/5; I am not sure whether `apply_records` updates `bad_record_ms` and
`missed_rounds` (it does not), so I must do that in `bms_slot` or `bms_control`.
Next: write `bms_slot`, `bms_control` and `bms_send_balance`.

## Block 3, before edit (~min 60)
Doing: `bms_slot` sets `slot_ms`, runs one measurement, tracks consecutive bad rounds
(`missed_rounds`, `bad_record_ms`) and always calls `bms_control`. `bms_send_balance` checks
whether `balance_update` re-evaluated (last_ms changed); on a re-evaluation it renews every
nonzero mask with duration 10 units and cancels a previously nonzero mask, otherwise it sends
only a changed mask.
Expect: still no scenario run until `bms_control` is filled in.
Result: edits applied (33 typed lines, 22 min block). I checked the logic against the
balancing check: a mask that stays nonzero is resent at each re-evaluation because the CMU
timer is 1 s; mask 0 is only sent to a module that was bleeding.
Feeling: confidence 3/5, still careful. Next: `bms_control`.

## Block 4, before edit (~min 80)
Doing: first half of `bms_control`: collect the latest records, integrate SoC over the real
elapsed time (100 ms for the first slot), run limits only on a fresh round (zero on a stale
round or from the second missed round; hold on the first missed round), run `protect_update`,
keep the F6 flag, and update the 120 ms "current safe to open" timer.
Expect: not run yet; second half still to add for contactor opening, balancing, STATUS, LIMITS.
Result: first half applied (33 typed lines, 22 min block). I left a marker line
`BMS_CONTROL_REST` where the second half goes so I can split the typing across blocks.
Feeling: confidence 3/5; the "hold limits on the first missing round" rule is the part I am
least sure about because the check says 0/0 after 150 ms with no round.
Next: add the remaining open/balance/STATUS/LIMITS code.

## Block 5, before edit (~min 100)
Doing: second half of `bms_control`: if `protect_update` asked to open and the current has
been in the 50 A band for 120 ms, send CONTACTORS 0 (and clear mains_closed unless the PDU
answers a run state); otherwise clear `prot.opened` so the request comes again. Then call
`balance_update` and `bms_send_balance`, send STATUS (SoC x10, min/max mV, hottest module,
flags) and LIMITS.
Expect: firmware should build; first scenario run should at least show addressing, precharge,
measurements and limits. Most checks may still fail because this is the first run.
Feeling: nervous, confidence 3/5 about the timing constants and the 120 ms open hold.
Result: first scenario run passed 18/18 checks, 34/34 points! F6 timeout 410 ms, F4 zero in
292 ms and recovery +14 ms, F9 zero in 8 ms and recovered in 100 ms, F7 opened 132 ms after
the 120 ms hold, SoC 400/400 samples in tolerance, cell 13 bled 3.00 s of rest.
Feeling after: relief and a bit surprised it worked on the first run; confidence 5/5.
Notes on the lab text for the organisers: `check` is not available even though problem.md
mentions host tests, and the PING "hop counter 1" wording differs from the starter code
(hop=0). Also some abbreviations needed the glossary.

BLOCK DONE