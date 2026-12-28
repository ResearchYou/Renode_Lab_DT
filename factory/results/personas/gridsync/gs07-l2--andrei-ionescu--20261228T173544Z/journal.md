# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter C first, then skimmed problem.md because the TODOs didn't explain the rules. This is PTP/BMCA with a median filter and holdover. Nothing here is really new except Zephyr/Renode wrapping it. The BMCA table and median are straightforward; filter needs an 8-sample window so 4 delayed samples still cannot outvote the clean ones. I'll write all the level-2 pieces in one pass, then run check.
Feeling: confidence 4/5, annoyance 1/5 (no CubeMX, no HAL, just a lab harness).
Next: implement state, bmca, filter, servo_hold, quality_lost.

## Block 1, before run 1 (~min 26)
Doing: implemented BMCA ordered compare and 16-entry master table with 2 s timeout; 8-sample lower-median filter with asymmetry subtracted; holdover returns the integral (learned crystal error), not the noisy last PI rate; lost quality returns HOLDOVER only if previously locked. Sample check passes (0 failed).
Expect: firmware builds and tracks the primary; maybe the PI gains are too hot with the 8-sample median lag, so I'm watching for swinging during the warm-up/congestion.
Feeling: confidence 4/5, annoyance 1/5. 92 lines in one block is a lot but I wanted the whole thing in place before running.
Next: run the twin and read the report checks.

## Block 1, after run 1 (~min 29)
Result: host suite is 115/115 and the build/trusted checks pass. But simulation never reports LOCKED on any node. The UART trace shows the offset swinging ±30 us: at 3 s it is 3564 ns, 4 s -16127, 5 s 28319, and it keeps ringing. The first step at 2 s works (steps 1), then the old PI gains (Kp 2.8/s, Ki 2/s^2) are clearly too hot for the 8-sample median's ~0.5 s lag. Classic loop instability: I added the median and forgot to retune the controller.
Feeling: confidence 3/5 now, frustration 3/5. The protocol side is fine; it is the control loop I have to fix. At work we would say "tune the loop after changing the feedback delay", not stare at the BMCA.
Next: lower the servo gains (probably Kp and Ki by 4x or more) and add a little damping if needed, then rerun. No hint yet; this one is obvious from the trace.
BLOCK DONE

## Block 2, before run 2 (~min 27)
Doing: lowered only the proportional gain, Kp 2.8 -> 0.8 per second; kept Ki at 2/s^2 so the integral still tracks the 2 ppm warm-up ramp with ~100 ns lag. Rough loop estimate with ~0.5 s median delay gives ~78 degrees phase margin now instead of negative.
Expect: offset stops swinging, acquire in a few seconds, all checks green or at least LOCKED/accuracy/thermal/holdover.
Feeling: confidence 3/5, curiosity 4/5. If 0.8 still rings I'll cut Kp further or reduce the filter lag; if it is sluggish during thermal I'll raise Ki.
Next: check native suite, then run the twin.

## Block 2, after run 2 (~min 33)
Result: still no LOCKED, and now the swing is slower and larger (offset ±100 to ±300 us, rate ±700000 ppb). Host suite still 115/115. My phase-margin estimate was wrong: I treated the loop as one integrator, but PI plus clock is two integrators (-180 degrees), so Kp must supply the phase lead and Ki was too high for the ~0.5 s median delay. Cutting Kp without cutting Ki made it worse. Also the rate commands went past the hardware's ±200000 ppb clamp and the integral kept winding.
Feeling: frustration 4/5, confidence 2/5. This is a controls problem wearing a PTP costume. Still no hint; I can see it in the trace.
Next: retune to Kp=1.2, Ki=0.8 for phase margin, and clamp the integral/rate to ±200000 ppb.

## Block 2, before run 3 (~min 35)
Doing: Kp 0.8 -> 1.2, Ki 2 -> 0.8, anti-windup clamp at hardware limit. Crossover around 1.3 rad/s should have ~25 degrees margin with the median delay, and the thermal ramp lag should be ~250 ns at Ki=0.8.
Expect: damped offset, LOCKED during quiet/thermal/congestion, HOLDOVER at 47 s.
Feeling: confidence 3/5, determination 4/5.
Next: check, then run the twin.

## Block 2, after run 3 (~min 40)
Result: PASS, 31/31 points, 15/15 checks, 13/13 task checks. Host suite 115/115. Acquire 11.51 s; quiet max error 0.081 us; thermal 0.360 us; congestion 0.360 us; honest quality LOCKED 100% with max error while LOCKED 0.403 us; holdover max error 0.713 us; best master correct; recovery slowest 4.99 s on pmu1 but under the 5 s limit. No step, max rate error 1.47 ppm; 6-9 requests/s.
Feeling: confidence 5/5, satisfaction 5/5. The protocol code was right from the first pass; it was the control loop delay that bit me. That is exactly the kind of thing that would happen when swapping a filter in on a real servo. Recovery at 4.99 s is close to the limit, but the run is green and I'm not going to poke a passing controller for no reason.
Next: done; report to the lab and write feedback.
BLOCK DONE