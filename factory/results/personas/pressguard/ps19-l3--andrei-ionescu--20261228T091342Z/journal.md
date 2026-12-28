# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: only inputs.c (TODO 3) and pg_scan() in scan.c (TODO 8) are stubs; the other six modules are complete and look reasonable C. Skimmed problem.md after. Level 3 safety inputs + scan. I'll write inputs.c first (pair disagreement timers, latching, open-then-closed then reset falling edge), then wire pg_scan. Expected: native suite should start passing input/twohand/stroke/valvemon/crossmon/scan checks once scan is in.

Wrote both files in one go (inputs.c full pair handling + pg_scan composition: watchdog, inputs, twohand, reset edge to inputs/sup/valvemon/crossmon, valve monitor armed on spool/cmd, stroke inputs, output word, crossmon compare). Expect sample suite mostly green. Note: typing pace says 135 lines -> block will be charged ~39 min.

## Block 1, after check (~min 20)
Ran `check`: all 24 sample checks PASS (SUMMARY pass=24 fail=0). Good start, no compiler warnings either. The hidden suite and full twin are the real test; next block I'll do a run-twin to see the 17 graded checks. Feeling confidence 4/5, frustration 1/5 — toolchain is Zephyr/west but the sample Makefile just uses gcc, fine.
Next: run-twin in block 2 and read the report.
BLOCK DONE

## Block 2, before run 1 (~min 39)
Doing: first full run-twin on the complete inputs.c + pg_scan. Expect sample behavior to hold on the emulated boards and most of the 17 checks to pass; watching for reset/reintegration or cross-monitor timing issues.
Feeling: confidence 4/5, curious whether the hidden suite agrees with my edge handling.

## Block 2, after run 1 (~min 42)
Result: 15/17 checks pass, native hidden suite 167/167. Fail E1-E3 and X1: after an input discrepancy fault the next closing stroke never starts ("ram was not closing", "reset after the fault before it moved nothing").
Diagnosis: my inputs.c cleared `cleared_closed` whenever a faulted pair was seen open again. Operator sequence is show open, show closed, then try a start and release before RESET; the last release wiped the "seen closed" flag, so the RESET edge never cleared the TH_L latch and the channel stayed LOCKOUT. Also fixed scan: pg_twohand_stop was called every LOCKOUT scan, re-arming need_release each time.
PATCH: keep cleared_open/cleared_closed latched once seen; only clear on reset edge (or disagreement resets closed). Wrote a host recovery test (E2 antivalent stuck TH_L_NC -> open -> closed -> start attempt -> reset -> start) -> now PASS, full sample 25/25.
Running run-twin again to confirm the graded E/X1 checks.
Feeling: confidence 4/5, annoyance 2/5 — wasted a run on a boolean that should not self-clear.

## Block 2, after run 2 (~min 45)
Result: run-twin passed 17/17, score 100/100, native hidden suite 167/167. E1-E3 and X1 both fixed; only those two changed. Input fault latching/recovery now keeps the open-then-closed evidence until the RESET falling edge, and E1/E3/X1 show their closing strokes with proper stops. Lab passed; that's me done. Tooling notes: sample `check` loop was quick, twin run takes ~5 min wall each, good enough. Zephyr here is just the app layer; devicetree/Kconfig untouched.
BLOCK DONE