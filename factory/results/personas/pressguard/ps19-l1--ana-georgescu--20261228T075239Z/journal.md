# Journal of Ana Georgescu

## Block 1, min 0-20

Read problem.md once end-to-end, then the starter headers, causal modules (scan/stroke/inputs/supervision) and sample suite. The structure is clean: three stubs, everything else fixed and the fixed scan wires the modules in the right order.

Implemented:
- twohand.c: 500 ms inclusive window, latched presses, `held` only while the valid start is still held, `need_release` set at start/stop so a held button can't retrigger.
- valvemon.c: agreement is `valve_closed == !valve_cmd`, timer reset on agreement or command change, latch only after >30 ms, clear on reset edge only when it agrees.
- crossmon.c: XSTATE builder with incrementing seq; rx uses pg_xstate_check on the partner connection id, resync on bad CRC/length/seq (ignored, no counters); compare latches silence >20 ms or valve-decision conflict >20 ms; reset edge clears both latches.

`check` native sample suite: 24/24 PASS (SUMMARY pass=24 fail=0). Typing check says 150 typed lines this block, so this block bills at 37.5 min; should have spread the three files over two blocks, but the code is done and clean.

Realism notes for mentors: the plant model's spool switches read open at boot until a valve closes once (odd for a NC "closed" switch; real valves would report closed at rest), and scan.c has a special `valve_armed` workaround for exactly that. Worth mentioning in the lab notes.

Expect on twin: all 17 checks pass if the hidden-timing edge cases match the spec; watch `crosslink-reject` (bad XSTATE must not fault), `comm-detect` reaction bounds, and `twohand` edge cases O5/O6/O9/A1.

Next: run the full twin once and read every check detail.

## Block 1, run 1 (~min 37)
Result: seed PG_SEED=1855763030, all 17 checks PASS, 100/100, hidden native suite 31/31. P had 7 strokes; O2 controller share 7.0 ms per channel, stop distance 15.25 mm, margin 36 ms. F1-F8 all within bounds and right class, XL1-XL6 ignored, X1 A valve off +27 ms, V1 LOCKOUT +40 ms.
Feeling: confidence 5/5, satisfaction 5/5. Nothing needed a second iteration or a hint.

Mentor notes:
- The task is realistic in structure (1oo2 valves, black channel, type IIIC two-hand, discrepancy timers, cross-monitor 4 ms/20 ms). A student who reads scan.c/stroke.c carefully can wire the three modules without guessing; the real work is boundary conditions (>30 ms, >20 ms, <=500 ms) and not latching bad XSTATE frames.
- Realism issues: (1) plant spool switches read open at boot until a valve closes once; a NC "closed" spool switch on real hardware would read closed at rest, and scan.c has a special valve_armed workaround for it. (2) twohand module treats `need_release=true` on a valid start, which is needed for anti-tie-down, but students may not see why from the header comment alone. (3) The operator model's antivalent NC contact is open while released (unusual wiring: NC contact wired so released reads 0), whereas the spec table says NC closed when released; inputs.c comment explains it, but it will confuse students reading only the glossary.
- What students will struggle with: exact inclusive/exclusive timing boundaries, clearing latched faults only on the RESET falling edge with the "seen open then valid closed" precondition (though that is in inputs.c, not their TODO), and crossmon resync after bad seq without counting errors.

BLOCK DONE