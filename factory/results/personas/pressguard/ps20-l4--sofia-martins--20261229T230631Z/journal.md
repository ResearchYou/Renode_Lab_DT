# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and LEVEL.md carefully. Level 4: only `pg_stroke_step()` in `stroke.c` is open, other 7 modules given. The statement defines many abbreviations (BOOT, IDLE, CLOSING, MUTED, DWELL, RETURN, STOPPED, LOCKOUT, SAFE; 1oo2; OSSD; TDC/BDC). Some terms are clear from the glossary; "cross-monitor", "passivation", "falling edge" I had to reread.

Ran `check` on the untouched starter: 19 pass, 5 fail (normal cycle closing, opening state sequence, O8 e-stop valves off, scan crossmon conflict SAFE, scan valve monitor LOCKOUT). That matches "starter press never moves".

Math/state notes before coding:
- Normal cycle: IDLE --twohand_start at TDC--> CLOSING --MUTE_ZONE on & not(TDC&BDC)--> MUTED --BDC--> DWELL --(now - t0 >= 200 ms)--> RETURN --TDC--> IDLE, increment strokes only if the RETURN followed a full cycle.
- Start below TDC in IDLE -> RETURN (no stroke increment at TDC).
- CLOSING abort -> STOPPED when curtain OSSD not both on or two-hand not held. MUTED/RETURN ignore curtain break and button release.
- E-stop open in any state except LOCKOUT/SAFE -> STOPPED, latch `estop_lat`, lamp_reset on until RESET falling edge with E-stop pair closed.
- Fault priority: LOCKOUT (input discrepancy or valve fault) beats SAFE (comm passivated or partner fault). Latches clear only on `reset_edge` when the underlying module fault is already clear (inputs/valvemon/supervision already processed the reset edge in `scan.c` before calling stroke).
- `out->faulted` flags the scan where a fault latch first rises; `lamp_reset = any_lat(st)` already handled by given `finish`.
Doing: wrote `pg_stroke_step()` with fault latches, reset-edge clearing, e-stop STOPPED latch, and the cycle/abort states. Typing-left says 57 of 60 lines this block, estimated block cost 38 minutes (over the 30-line pace, so slower).
Result: `check` sample suite 24 pass, 0 fail (was 19/5). The two stroke tests, e-stop test, crossmon SAFE and valve monitor LOCKOUT now pass.
Feeling: confidence 4/5, relief that the sample suite is green; worried about hidden edge cases (reset edge with fault not yet cleared, D2, F10 boundary, partner conflict timing).
Next: run the full twin to see the 17 graded checks.

## Block 1, run 1 (~min 38, after typing pace cost)
Result: 10/17 checks passed, 56/100. boot-ready failed: first STATUS state=6 (STOPPED) at 0.004 s. My e-stop test saw raw inputs = 0 before the first INPUT telegram arrived, treated that as both E-stops open, and latched STOPPED. Because the channels never became IDLE the operator events O2-O8 were skipped (only 1 stroke).
Doing: guarded the e-stop stop in BOOT so it only applies once `in->permit` is true (after two valid telegrams). No other state changed.
Expect: channels reach IDLE at ~0.1 s and all operator checks run.

## Block 1, run 2 (~min 38)
Result: 17/17 checks PASS, 100/100, verdict pass. Boot IDLE at 0.099 s, production 7 strokes, O2 curtain share 7.0 ms on both channels, dwell ~210-220 ms, all comm/input/valve/channel-loss/crosslink checks passed.
Feeling: confidence 5/5, very relieved. The trickiest part was remembering that `raw=0` at boot is "no telegram yet", not an open E-stop. I also had to carefully follow that reset edges are processed by the other modules in `scan.c` before `pg_stroke_step`, so the stroke latches clear only when the corresponding `in->*_fault` is false on that edge.
Next: session passed, write feedback.

BLOCK DONE

