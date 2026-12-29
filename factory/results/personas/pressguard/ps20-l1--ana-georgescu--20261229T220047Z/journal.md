# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md end to end once, then the three stub headers and the given scan/stroke/codec/supervision code. The interfaces are clean and the state structs already say what each module owns. Implemented:
- twohand.c: latch first press, 500 ms window inclusive, hold requires both, anti-tie-down via need_release.
- valvemon.c: agree = closed != cmd, 30 ms exclusive limit (>30 latches), clear on reset edge only if agree.
- crossmon.c: build XSTATE with tx conn id and incrementing seq; rx checks length/CRC with rx conn id and next seq (wrong seq desyncs); compare tracks conflict and 20 ms silence (>20 latches), reset clears latches.
Expect: sample native suite all 24 pass; first run should show whether the twin behaves like the spec.
Feeling: confidence 4/5, curiosity 3/5. The plant model's operator leaving NC open at rest is unusual for a real antivalent pair, but the inputs.c comment explains it; mentor note.

## Block 1, check 1
Result: sample native suite 24/24 PASS. Typed 144 lines, so this block is already charged 36 min; stopping here before the twin run to keep the block accounting sane.
Feeling: confidence 4/5, satisfaction 4/5.
Next: run the twin on the untouched logic and read the full report/logs.

BLOCK DONE

## Block 2, before run 1 (~min 36)
Doing: running the twin on the first implementation; sample suite already 24/24.
Expect: core mechanics work; watch for timing-check failures (watchdog/reintegration/crosslink) and realism issues.
Feeling: confidence 4/5, curiosity 4/5.

## Block 2, after run 1 (~min 40)
Result: PG_SEED=1609348727, all 17 checks PASS, 100/100, 7 strokes in P. Valve-off margins good: curtain share 7.0 ms/channel; O2 stop 14.25 mm with 36 ms margin; O8 28 ms; V1 LOCKOUT +32 ms; X1 A off at +28 ms. No hints needed.
Realism notes for mentors: 1) The model's released two-hand NC is open, not closed, which contradicts real antivalent wiring; inputs.c documents it, so students must follow the model rather than hardware intuition. 2) The response budget (20 ms controller share) is comfortable: a 4 ms scan plus 8 ms slot is 7 ms measured here; still worth explaining why scan-blocking work matters. 3) The plant's BDC dwell measured 210-220 ms against a 200 ms spec, inside the +/-48 ms tolerance, realistic enough for a Renode twin. 4) The crosslink XL faults being ignored without any fault/counter matches a sensible black-channel design; good teaching point that crosslink validity is stateless apart from seq.
What students will struggle with: antivalent released state; anti-tie-down rearm (need_release) and O6; exclusive boundary semantics (>30 ms, >50 ms, >20 ms, <=500 ms); crossmon wrong-sequence resync vs CRC error ignore; valve monitor agreeing direction (closed != cmd). The headers/struct fields are a strong scaffold.
Solved without hints; stopping here.

BLOCK DONE

