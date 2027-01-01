# Journal of Ana Georgescu

## Block 1 (~min 0-10)
Read the whole problem statement once, plus fusion.c, health.c, hub.c and the headers. The starter control.c is empty. fusion/health look sane; the sensor hub calls control_step at 500 Hz with dt=2 ms and writes mode/pulse/LOOP after.
Wrote a first full control.c: mode machine (DISARMED/TAKEOFF/HOLD/FAILSAFE/LANDED, failsafe latched via mode, LANDED latched), cascade outer P 2.2 (m/s)/m clamped to [-1.1, +2.1] m/s, inner P 0.35 throttle per m/s plus integral of speed error (Ki 0.70) with conditional anti-windup and integral clamp [-0.30, 0.50], feed-forward 0.65 hover throttle, 20 us/step spin-up ramp (100 us/10 ms), failsafe vz from health clamped [-0.8,-0.2].
Expect: native sample suite mostly green; real flight likely needs gain tuning (brownout recovery and smoothness are my worries).
Native check: 16/16 PASS. Good baseline; the sample suite does not test smoothness or the brownout recovery timing.
Run 1 (host suite red before flight): 49/50 native checks, only failure is largest sink speed 1.295 m/s vs 1.2 limit. The real speed overshoots the commanded one by ~18%, exactly as the problem warned. Climb at 2.1 m/s passed the climb limit (so 2.5 check okay).
Fix: lower VZ_SINK_MAX from 1.1 to 0.9 m/s. Everything else untouched.
Run 2: 30/30, all 16 checks pass on both flights. Sink limit fixed (max sink 1.06 m/s with 0.9 command). Climb 2.23 m/s with 2.1 command. Brownout recovery overshoot 0.022 m, mean error -0.042 m in 31-32 s. Gust max deviation 0.117 m, payload 0.089 m, quiet RMS <=0.028 m. Throttle total variation 1.414/1.225 vs 3.5 limit. Failsafe landings 49.1/49.7 s, touchdown ~0.34 m/s. Native 50/50. Two twin runs total.

Mentor notes (realism / teaching):
- Starter has almost no hints in code; the header struct gives no room for mode-latch/ramp history, so static state is needed or latch via mode field (I latched failsafe through s->mode and ramp through s->pulse_us). The problem says static state is allowed, but a student may not realise it without re-reading.
- Host suite is the real gate and caught the 1.2 m/s sink limit with a 1.1 m/s command (18% speed overshoot). Good teaching moment; the "command less" hint in the statement is essential and realistic for a cascade with a 40 ms motor lag.
- The quoted 13-minute twin queue for the first run was painful for a hackathon setting; the 2-4 minute note understates it under load.
- Fusion/health look sane. The stuck-vs-slow-barometer distinction in health is well explained. The fake "harmless hiccups" described in the statement could scare students into lowering stuck thresholds, but health.c is given and works.
- One realism quibble: BARO_P stuck 1.5-3 m away would in reality also trigger the slowness/dropout pattern detector; here the value-repetition check is clear and deterministic.
- Students will most likely struggle with: anti-windup integral freeze, brownout stiffness, and throttle variation budget. Would explain the cascade, saturation and why the inner loop needs an integrator (hover throttle varies with mass/battery).

Session solved. BLOCK DONE

