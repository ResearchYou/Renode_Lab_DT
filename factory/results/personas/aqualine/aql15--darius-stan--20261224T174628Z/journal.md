# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, found the four TODO functions in control.c. Looked at control.h and registers.h for the names. The spec is pretty explicit, basically Python-ish if/else and a PI formula. Wrote all four functions at once. First check refused because the full-file rewrite counted 151 changed lines; restored the starter comments and only added the logic (54 lines changed).
Result: check PASS all 5 sample control tests plus test_modbus.
Feeling: confidence 4/5, relief. Still tired but that was easier than expected.
Next: run the twin and read the verdict.

## Block 1, run 1 (~min 54)
Did: run-twin on the full solution.
Result: 43/43 points, 9 of 9 new checks green on first twin run. level-band, chlorine-band (settled 0.79, 89% in band), dose-response (+25 mL/h), turbidity-interlock, failsafe-dose, alarm-word, dose-clamp, dose-antiwindup, pump-overtemp, level-invalid-hold, interlock-invalid all PASS.
Feeling: confidence 5/5, happy. Done in one go, cool sim tho.
Next: submit / done.
BLOCK DONE