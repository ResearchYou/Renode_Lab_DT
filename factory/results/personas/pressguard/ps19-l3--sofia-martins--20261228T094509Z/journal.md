# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md carefully. Level 3: I must write `inputs.c` (TODO 3) and `pg_scan()` in `scan.c` (TODO 8); the other modules are given complete and I should read them (I did read the headers and .c files).
Things I had to look up in the glossary: OSSD (light curtain safety outputs), 1oo2, black channel, PDU, CRC, equivalent/antivalent pair, discrepancy time, passivation, reintegration, TDC/BDC, cross-monitoring, lockout. Many abbreviations in the task table (O1, O2, D1, F1, V1, XL1, E1, X1, C1) are only explained later in the fault tables; I noted them and kept reading.
Equations I write before coding for `inputs.c`:
- ESTOP healthy: b0=1 and b1=1; disagreement = b0 != b1. OSSD healthy: b2=1 and b3=1; disagreement = b2 != b3.
- Disagreement latches fault when (now - t0) > 50 ms (50 exactly is allowed).
- Antivalent TH_L: pressed (b4=1,b5=0); released (b4=0, b5=0 or 1); disagreement only (b4=1,b5=1).
- stop_now = NOT(ESTOP healthy AND OSSD healthy).
- Clear only on falling RESET edge (reset_prev=1, reset_now=0) after open/released THEN valid closed/pressed.
Next: run the starter sample suite with `check` to see what fails (as the hints suggest).

## Block 1, check 1 (~min 0-1)
Doing: ran `check` on the untouched starter.
Result: 16 pass, 8 fail: the three `inputs` checks, the stroke cycle and O8 checks (because pg_scan is still the stub, so BOOT never leaves), the scan crossmon check and the scan valve monitor check.
Feeling: confidence 3/5, not surprised; the stub TODO 3 always stops and TODO 8 never runs the modules.

## Block 1, before run 1 (~min 20)
Doing: wrote `inputs.c` (pairs, 50 ms timers, latch, falling-edge reset clear after open/released then closed/pressed, lamp_reset) and filled `pg_scan()` (watchdog, inputs, twohand, reset edge to sup/inputs/valvemon/crossmon, armed valvemon, stroke input with permit and partner LOCKOUT/SAFE start suppression, outputs, crossmon compare, send_due).
Result of `check`: 24 pass, 0 fail on the sample suite. I had to squeeze the code into 59 typed lines to stay under the 60-line hard allowance, so the formatting is dense.
Expect: full run may still reveal timing details the hidden suite checks (especially exact edge ordering in the scan).
Feeling: confidence 3/5, curious about the twin checks. Running the full twin now.

## Block 1, after run 1 (~min 58)
Result: 16 of 17 checks pass, 95/100, and the hidden native suite is 167 pass / 0 fail. Only `channel-loss` fails: X1 at 13.561 s in segment E, "the ram was not closing ... the two-hand start before it, or the reset after an input fault before it, moved nothing".
Diagnosis: the last E fault before X1 was E2 (TH_L_NC stuck closed, an antivalent pair). In my inputs.c clearing logic I wrote `if (op) { cleared_open=true; cleared_closed=false; }`: if the operator showed the pair open then valid closed, and then released the buttons again before the RESET edge, `cleared_closed` was erased. For the antivalent two-hand pair, releasing the buttons (needed to press RESET) sets NO open again, so the fault never cleared on reset. For equivalent pairs ESTOP/OSSD, releasing buttons does not toggle the contacts, which is why E1 and E3 worked. The spec says "has been seen in its open state and then in its valid closed state" - past events, so both flags should stay set until the reset edge.
Doing: changed that line so `cleared_open` and `cleared_closed` are not reset by a later open state; only the reset edge clears them.
Result: sample `check` still 24/24.
Expect: post-E2 reset clears LOCKOUT, the next two-hand start closes, X1 is shown, A drops its valve within 45 ms of B halting. Re-running the twin.

## Block 1, after run 2 (~min 65)
Result: all 17 checks pass, 100/100, task 15/15. Hidden native suite 167 pass / 0 fail. Channel-loss now passes: X1 at 13.125 s, A valve off at X1 + 27.0 ms; C1 shift 14 ms causes no cross-monitor fault. New seed 920155429 shows the timing-sensitive checks pass again (O2 margin 36 ms, controller share 7.0 ms, dwell 210-230 ms, V1 LOCKOUT +40 ms).
Feeling: relief, confidence 5/5. My interpretation of "has been seen ... and then ..." as past events (sticky flags until the reset edge) fixed the E2 antivalent fault recovery. The task statement is very dense; the glossary helped, but several abbreviations and the exact status of `cleared_closed` after a later open state were only clear after re-reading the E1-E3 section and the hint-order diagnostics. Undefined/terse terms I noticed: the O/F/D/V/XL/E/X/C codes are only defined in the later tables, not in the glossary, and `pg_inputs_waiting_reset` wording ("has been seen open then closed" vs "waiting for that reset edge") is subtle.
BLOCK DONE