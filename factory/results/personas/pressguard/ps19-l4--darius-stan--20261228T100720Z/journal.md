# Journal of Darius Stan

## Block 1, start (~min 0)
Read the examples and the state table (source: problem.md "Channel states and transitions").
Starter sample suite has 5 fails, all around stroke/faults (source: check output).
Typed the normal cycle first: BOOT -> IDLE -> CLOSING -> MUTED -> DWELL -> RETURN, plus curtain/button abort and e-stop -> STOPPED with reset edge.
Expect: sample normal-cycle and O8 checks go green; fault tests still red until I add LOCKOUT/SAFE.
Feeling: confidence 3/5, frustration 2/5. The C struct names are weird but the switch is just Python if/elif.
Result: normal cycle and O8 green; only SAFE/LOCKOUT tests left red (22 pass, 2 fail). I typed 38 lines, so the block cost 38 minutes even though it felt like 15.
Next: hook up input_fault/comm_fault/valve_fault/partner_fault latches into LOCKOUT and SAFE, and let reset_edge clear them.
BLOCK DONE

## Block 2, start (~min 64)
Added fault latches: input/valve -> LOCKOUT, comm/partner -> SAFE, LOCKOUT wins, reset edge clears only faults whose module already cleared (source: problem.md fault table and reset rules).
Expect: the two remaining sample fails go green.
Feeling: confidence 3/5, frustration 3/5. Typing lines costs way more time than I expect.
Result: sample suite 24/24 green. Trying the twin to see real checks.
Expect: maybe the full run catches edge cases the sample did not.
Next: run-twin.
Result: native hidden suite 167/0 passed, 8/17 checks. Valves/network/fault tests pass, but press never got IDLE at boot: first scan had inputs=0 so my e-stop code latched STOPPED before any telegram arrived (state=6 at 0.004 s).
Fix: in BOOT ignore raw all-zero inputs until permit is true (source: run log boot-ready detail).
Expect: channels boot to IDLE, strokes run, most fails disappear.
Feeling: confidence 4/5, frustration 2/5. At least the fault parts already work.
Result: sample still 24/24 after the BOOT guard. Tired, stopping the block here; next run should show if the press actually moves now.
BLOCK DONE

## Block 3, run (~min 67)
Twin after boot fix: 15/17 checks, 89/100. Only E1-E3 and X1 fail, both after an input fault where E1 opened an e-stop contact first.
Bug: E1 sets estop_lat in CLOSING, then input discrepancy latches LOCKOUT; my reset edge left LOCKOUT -> IDLE but did not clear estop_lat, so every later two-hand start was ignored.
Fix: clear estop_lat on the LOCKOUT/SAFE -> IDLE reset transition when the e-stop pair is closed.
Expect: E1/E3 recover, X1 shown, 17/17.
Feeling: confidence 4/5, frustration 2/5. The twin is actually cool when the bar goes from 45 to 89.
Result: 17/17 checks, 100/100, verdict pass. E1/E3 recover, X1 caught, all green.
Feeling: confidence 5/5, frustration 1/5. Long text but the state table was basically a big if/elif, and the twin gives good error messages.
BLOCK DONE

