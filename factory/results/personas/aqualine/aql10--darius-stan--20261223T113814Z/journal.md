# Journal of Darius Stan

## Block 1, start (~min 0)
Sat down, skimmed problem.md for the checks and TODOs. This is C, never wrote firmware before, but the starter compiles and the task is just four functions in control.c. Filled in level hysteresis, turbidity interlock and alarms from the bullet list (source: problem.md "Your task"). Left chlorine PI as the 180 fail-safe for now, will do it next block after seeing what the judge says.
Expect: level, turbidity and alarm checks maybe green, chlorine band red.
Feeling: confidence 3/5, tired 3/5.
Next: run-twin.

## Block 1, after run 1 (~min 10)
Result: 31/33 points. Only dose-response failed, because dose is still fixed 180. Level, turbidity interlock and alarms all green on the first try (cool sim tho).
Doing: wrote the chlorine PI now: integrator starts 190, error in mg/L, clamp 0..400, no integration while saturated, 180 and integrator=180 when reading invalid, dt=0 on first valid call (source: problem.md "control_chlorine", hint topics mention base dose and clamp both ends).
Expect: dose rises after 17 s, everything green.
Feeling: confidence 4/5, still tired.
Next: run-twin.

## Block 1, after run 2 (~min 22)
Result: 33/33, everything green. Dose-response passed (190 -> 215, rise 25). Done in 2 runs, no hints. Honestly the starter did most of the work, the problem statement was long but the TODOs told me exactly what to write. The PI took me a bit because of mg/L vs x100 units.
Feeling: confidence 5/5, relieved.
Next: done.

BLOCK DONE