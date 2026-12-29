# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, LEVEL.md, all headers and given modules. Level 3: only inputs.c and pg_scan().
Realism note: layering and the 4 ms k_timer + work queue in main.c are reasonable; the pure
pg_stroke_step() struct API is more test-friendly than most production safety firmware, but the
black-channel protocol story is realistic.

Wrote inputs.c and pg_scan(); sample check 24/24 PASS.

## Block 1, run 1 (~min 37)
Result: 15/17. native-suite 167/0, P/N all pass including all comm and valve checks. Segment E
fails input-discrepancy (E1/E3 ram not closing: start after earlier fault reset moved nothing)
and X1 (same: no closing stroke in E). Everything else green, including C1 no fault.

Diagnosis: in inputs_update I cleared cleared_closed whenever the pair was later seen open.
After E2 the operator repairs, shows open then closed, tries a pre-reset start, then releases
the buttons to press RESET: the release set cleared_open and wiped cleared_closed, so the reset
falling edge did not clear the latched fault. The spec says "has been seen open and then
closed" (historical sequence), not "is closed now". Removed the wipe; cleared flags are reset
only when the reset edge actually clears the fault.

Expect: E1-E3 and X1 pass on rerun.
Next: check then run-twin.
Feeling: confidence 4/5, frustration 2/5. Should have caught that release-before-reset order.

## Block 1, run 2 (~min 40)
Result: 17/17 pass, 100/100. Seed 1084147670. check 24/24, native suite 167/0.
Notes for mentors: the twin behaves plausibly for this level; the hardest spec subtleties are
(1) the latched fault clear sequence is historical ("seen open then valid closed"), so a later
release before the RESET edge must not wipe cleared_closed; (2) antivalent NO/NC changes 3 ms
apart create a legal transient disagreement that must not confuse that sequence; (3) the
pre-reset two-hand start in LOCKOUT must not arm a stroke. The typing accountant is much stricter
than the nominal 80 lines: a first draft of ~150 net useful lines already cost 37 session minutes,
which students will notice. Level 3 feels realistic as a black-channel safety exercise.

BLOCK DONE