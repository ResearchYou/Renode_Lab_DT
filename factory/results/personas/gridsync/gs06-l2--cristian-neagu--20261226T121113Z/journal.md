# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Doing: read problem.md and starter. Filled in all five TODOs in one pass (bmca compare/table, median filter with asymmetry minus, hold returns integral, quality holdover). Copied the level 1 PI servo as is.
Expect: native tests pass; sim may be shaky on congestion/servo.
Result: pending.
Next: run-twin.
Result: build+host 115/115 green, but sim never LOCKED. Error curve swings +/-3us with ~7s period. Servo is oscillating now that the median filter adds delay. Need lower gains.

## Block 2, run 2 (~min 38)
Doing: shrink median window to 5 (still tolerates 2 late per 8) and drop PI gains to Kp=0.2/s, Ki=0.6/s^2, with a milli-ppb integral so small offsets aren't truncated.
Expect: oscillation gone, LOCKED quickly, thermal tracked.
Result: pending.
Next: run-twin.

## Block 2, run 3 (~min 45)
Doing: saw offset swinging +/-50 us and rate +/-80 ppm in the firmware print. My low gains had too little phase boost relative to the integral. Set Kp=2.0/s, Ki=0.8/s^2 (zero at 0.4 rad/s) so the PI phase lead beats the ~0.4 s filter delay.
Expect: damped, lock within a few seconds, thermal error ~250 ns.
Result: pending.
Next: run-twin.

## Block 2, run 3 result (~min 52)
Result: ALL GREEN 31/31! largest error 0.311 us, LOCKED at 10.55 s, holdover 0.109 us, recovery 1.41 s. The Kp/Ki ratio was the whole fight.
Feeling: hype, 5/5. Fast loop, would play again. The median+servo tuning took most of the time; the report hints ("it swings since the filter is in") were spot on but I only took zero hints.
Next: done.

BLOCK DONE

