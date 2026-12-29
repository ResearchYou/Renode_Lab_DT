# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, scan.c, stroke.c, headers) before the problem statement. Level 4: only `pg_stroke_step()` in stroke.c is open; 7 modules already done. Skimmed problem.md for the state table, faults, lamps and timings.
Did: implemented the whole state machine in one go — fault latches (input/valve -> LOCKOUT, comm/partner -> SAFE, LOCKOUT wins), reset falling edge clears latches, e-stop -> STOPPED latched, BOOT->IDLE on permit + e-stop closed, normal IDLE->CLOSING->MUTED->DWELL(200ms)->RETURN->IDLE with stroke count, curtain/button aborts in CLOSING, retry below TDC -> RETURN.
Expect: sample suite passes, maybe hidden edge cases around reset/estop.
Feeling: confidence 4/5, frustration 1/5. Feels like standard STM32 state-machine work, just Zephyr plumbing I did not write.
Next: check sample suite.

## Block 1, after check and run 1 (~min 27)
Did: `check` -> 24/24 sample tests pass (input/state machine basic checks green, hidden 167/167 native suite also passed on the twin). `run-twin` -> 9/17 checks pass, 50/100.
Result: channels report state=6 STOPPED at 0.004 s; boot-ready fails. Cause: before the first INPUT telegram `last_inputs` is 0, so my e-stop check latched a stop in BOOT. Also mid-stroke stops at p=394.29 mm: in CLOSING I checked button release before entering MUTED, and the operator releases at the mute-zone edge.
Fix: don't latch e-stop/STOPPED in BOOT; check mute_zone_ok before the CLOSING abort.
Feeling: confidence 3/5, frustration 2/5. Annoying boot detail, but the rest (comm-detect, crosslink, valve monitor, native suite) passed on the first go.
Next: rerun check and the twin.
BLOCK DONE

## Block 2, check + run 2 (~min 47)
Did: `check` still 24/24 PASS. `run-twin` seed 1116515804.
Result: 17/17 checks PASS, 100/100, verdict=pass. boot-ready both IDLE at 0.099 s; 7 strokes in P with 220 ms dwell; O2 share 7.0 ms; O8 reset/estop clean; E1-E3 and D2 lockouts clean; V1 LOCKOUT +40 ms; XL1-XL6 ignored; X1 A valve off +29 ms. Operator P 19 events, strokes=7; operator E 6 events, strokes=2.
Feeling: confidence 5/5, satisfaction high. The fixed bug in BOOT and the CLOSING/MUTED ordering were the only real issues; the rest worked first time.
Next: session complete.
BLOCK DONE