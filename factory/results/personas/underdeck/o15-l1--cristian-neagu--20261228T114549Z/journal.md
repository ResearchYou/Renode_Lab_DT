# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md and the starter. control.c is empty; fusion and health are given. Wrote a cascade: P altitude -> vz_cmd clamped, PI on vz error with feed-forward 0.55, freeze integrator when saturated, pulse rise clamp 19us/2ms. Running `check` to see the sample suite.
Expect: maybe compile, modes and ramp pass; tuning might be off.
Result: sample suite 15/15 PASS on first check. Typing ate 94 lines so block runs long (~37 min).
Next: run the twin and look at the first red check.
Run 1 (~min 38): all 16 checks green, 30/30 first try. Nice — guess the cascade numbers were close enough. Body wanted to see a red line to tune against, but nothing to fix.
Result: pass.
Feeling: confidence 5/5, mild surprise, a bit of "huh, that was it?"
BLOCK DONE

