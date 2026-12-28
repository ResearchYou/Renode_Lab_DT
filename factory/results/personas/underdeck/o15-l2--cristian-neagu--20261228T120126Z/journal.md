# Journal of Cristian Neagu

## Block 1, before run 1 (~min 3)
Doing: wrote health.c from the spec: new sample, stuck (4 repeats after first), missing >0.5s, latch fault, descent -0.35 high / -0.20 low, touchdown at -0.015 in failsafe. Native sample tests green 15/15.
Expect: first flight run should show baro-fault and landing checks.
Result: pending.
Feeling: confidence 4/5, tired but focused.
Next: run-twin.
After run 1: host suite 47/48 — new_baro_sample counted 62 of 63 because my first call didn't flag a changed seq when have_baro was 0. Fixed: compare seq regardless of have_baro. check green again.
Feeling: confidence 3/5, annoyed the host suite stopped the flights over one sample flag.
After run 2: 30/30, all 16 checks green on both flights. Stuck fault detected in 0.093 s, missing in 0.500 s, landings ~49.7-50.0 s, touchdown ~0.40-0.42 m/s. Done.
Feeling: confidence 5/5, happy with the loop speed.

BLOCK DONE

