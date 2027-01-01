# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0)
Read the starter files first (main.c, control.c, seq.c, plan.c, corridor.h), then skimmed problem.md because it has a lot of stuff I did not expect (Zephyr, Renode, RS-485 frames).
What I saw: level 1 control.c is a 1 ms loop on uptime; level 2 needs SYNC clock correction, frame filtering, holdover, fault flashing then RESET restart. seq.c and plan.c mostly there, plan_decode was missing.
Did: wrote CRC-16/CCITT-FALSE and frame_parse in frame.c; added plan_decode in plan.c; rewrote control.c with a corridor-time accumulator corrected by slew_ppm on SYNC, 0x0F/0x10+node filtering, all-red wait for the grid, and fault->flash until RESET. Kept 50 ms flash halves and existing pedestrian/debounce logic (source: control.c level 1, problem.md R6/R9/R14).
Ran `check`: 9 cases, 0 failed, CRC example 0x29B1 passes.
Expectation for run 1: build and startup/phase-order/pedestrian should be basically the level 1 controller. I am least sure about the SYNC latency (if the corridor time in the frame is from when it was sent, my clock may sit a few ms off) and about the all-red wait in AR_CROSS with plan spare time. Let's see the report.
Feeling: confidence 3/5, annoyance 2/5 at the wall of rules; Zephyr is weird compared to CubeMX but the given main hides it.
Next: run-twin and read which checks fail first (build, host-tests, run-completes, then corridor-offset).

## Block 1, run 1 result (~min 33)
Result: 34/34, 17/17 checks passed on the first run. Build and host tests (80/80) green; grid error 1.8 ms (limit 5), cycle change 1.2 ms (limit 6), holdover 1.37 ms, fault flash 0.8 ms after the fault. Simulation reached 65 s, busy ~1.4 %.
Feeling: confidence 5/5, satisfaction 4/5. I expected the SYNC/filter/fail-safe rewrite to need a couple of debug runs; keeping the CRC parser strict and letting the corridor accumulator absorb slew worked. Still not a fan of the Zephyr/Renode tooling and the wall of rules, but the report is readable.
Next: nothing left to fix; session should be done.
BLOCK DONE