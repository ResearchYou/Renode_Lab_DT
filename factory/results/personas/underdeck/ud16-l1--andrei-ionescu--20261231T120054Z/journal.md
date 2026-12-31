# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Looked at the starter first: fusion.c and health.c are complete, control.c is just a stub with a memset. So the whole job is control.c: mode state machine plus a cascade (altitude -> vz -> throttle). Skimmed problem.md after; it's the usual STM32-style register hub, no Zephyr API needed in my file, just plain C. Good.
Notes from problem: climb limit 2.5 m/s, sink 1.2 m/s, failsafe -0.8..-0.2, ramp 100 us / 10 ms. Hover throttle varies per flight and with battery/mass, so integral on speed error is a must, with conditional anti-windup when saturated (brownout). I'll put a fixed 0.58 feed-forward near hover so the integrator has less to learn. I'll use outer P gain ~0.9 with vz_cmd clamped +1.8/-0.85, inner P 0.10 + I 0.25. Conditional integration only when not pushing further into saturation. Ramp the pulse by at most 20 us per 2 ms step (=100 us / 10 ms).
Expect: compiles, sample suite mostly green on first shot; may need gain tuning on constant-disturbance test.

## Block 1, check and run 1 (~min 34, charged for 120 typed lines)
Result: check 15/15 PASS on first try. run-twin: 16/16 checks, 30/30 points, PASS. Both flights land, stuck fault detected in 0.092 s, missing in 0.500 s, brownout overshoot 0.097 m, max climb 2.48 m/s (tight against 2.5 but passes), touchdown ~0.34 m/s.
Feeling: satisfaction 5/5, surprise 3/5 — the gains I picked from the plant gain (26 m/s^2 per throttle unit) worked straight out of the gate. Some margins are thin (mean altitude error 31-32 s -0.197 vs 0.20 limit; climb 2.481 vs 2.5). If I had more time I'd lower VZ_CLIMB_MAX to 1.7 and bump KP_ALT slightly, but it's a pass and I'm not touching green code without a reason.
Next: done, write feedback.
BLOCK DONE