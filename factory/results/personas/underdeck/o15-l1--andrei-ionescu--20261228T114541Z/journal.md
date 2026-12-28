# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter `hub.c`, `fusion.c`, `health.c` first — fusion and health look complete, only `control.c` is a stub. Skimmed `problem.md`: two loops, P altitude -> vz_cmd, PI on vz -> throttle, modes, ramp, anti-windup. Standard cascade, I've done this on STM32. Zephyr/Renode is new but hub.c hides the registers.
Doing: wrote control.c with modes, cascade (Kp_z=2.5, Kp_v=0.5, Ki=1.2, ff=0.55), conditional-integration anti-windup, 100 us/10 ms pulse ramp, failsafe clamp.
Expect: host sample suite should mostly pass; maybe tuning needed on the constant-disturbance check.
Feeling: confidence 4/5, frustration 1/5. The Zephyr part isn't even visible from here.
Next: run `check`.
Result: check 15/15 PASS. Sample suite is green on first try.
Feeling: confidence 4/5, frustration 1/5. Good, now the real twin.

## Block 1, run 1 (~min 32)
Doing: running the twin on the same code.
Expect: build ok, modes/ramp/landing ok; hold-accuracy / actuator-smoothness / anti-windup are the risky ones with these gains.
Feeling: confidence 3/5, frustration 1/5. Let's see what the physics model says.
Result: Build and trusted-inputs pass; host suite 47/48. The one failure: largest sink speed 1.208 m/s vs limit 1.2. My SINK_VZ_MAX=-1.0 and the real speed overshoots by ~20 %, exactly as the problem warned. Set -0.90 next block.
Feeling: confidence 4/5, frustration 2/5. Annoying that one check blocks all 13 flight checks — same as a Keil build error blocking the whole test bench, but it's a 1-line gain tweak.
Next: lower SINK_VZ_MAX to -0.90, check, run twin.

BLOCK DONE

## Block 2, start (~min 32)
Doing: changed SINK_VZ_MAX to -0.90 to leave margin under the 1.2 m/s sink limit.
Expect: host suite 48/48, flight checks now run.
Next: check, then run-twin.
Result: check 15/15 PASS.
Doing: running twin run 2.
Expect: host suite 48/48, flight checks execute. Not sure about smoothness/windup margins.

## Block 2, run 1 (~min 32)
Feeling: confidence 4/5, frustration 1/5.
Result: 30/30, 16/16 checks pass — both flights pass. Host suite 48/48. Takeoff 0.97 s, climb 1.8 s, quiet-window RMS 5-17 mm, brownout overshoot 10 mm, touchdown 0.34 m/s, throttle TV ~2.05 (limit 3.5). Sink command -0.90 gave max sink 1.068 m/s, climb max 2.12 m/s. Failsafe detection 0.099 s stuck / 0.500 s missing.
Feeling: confidence 5/5, frustration 1/5. Clean pass in two twin runs; the only tuning needed was the sink command margin. This cascade is exactly the STM32 attitude/altitude loop I've written before, just hidden behind hub.c. Zephyr itself never really showed up — no devicetree, no west, nothing I'd put on a CV beyond "compiled with Zephyr once".

BLOCK DONE