# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down, opened problem.md. It's a long one, skimmed to the four stubs in control.c. No idea what Renode is, but the starter does all the Modbus stuff so I just need to fill the control functions. Copy-pasted the rules straight from the task text into C: hysteresis pump, PI chlorine, turbidity latch, alarm word.

## Block 1, check 1 (~min 5)
Ran `check`. Level, chlorine PI, failsafe and alarms pass. Turbidity interlock fails on the "timer resets after invalid readings" case. My latch flag was wrong: I kept `turb_calm_running` true through invalid/high readings so the calm timer wasn't actually restarting when valid readings came back. Changed it to clear the running flag on invalid/>=2 NTU so the next sub-2 NTU reading starts a fresh 2 s window (source: test_control.c failure message).

## Block 1, check 2 (~min 10)
`check` now passes all sample control tests plus test_modbus. About to run the twin for the full plant check.

## Block 1, run 1 (~min 11)
Doing: full firmware with the four control functions implemented.
Expect: level-band, dose-response, turbidity-interlock and alarm-word should go green; bus checks were already green.
Result: 33 of 33 points, all green. Nice, one run and done. The loop check -> run-twin is fast enough, though waiting ~2 min per twin is a bit of a drag at 2 a.m.
Feeling: confidence 5/5, frustration 1/5. Ready for pizza.
Next: done.

BLOCK DONE