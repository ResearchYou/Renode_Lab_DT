# Journal of Darius Stan

## Block 1 (~min 0-30)
First look at the problem. It's a drone altitude firmware in C. I know Python, so the headers look weird but the field names sort of make sense. Source: problem.md and fusion.h/control.h/health.h.

Asked hint 1 (source: hint 1), ran `check` on untouched starter: 4 pass, 9 fail. The four safety defaults pass, everything real fails. Felt okay, at least it builds.

Started TODO 1 in fusion.c: calibrate_acc and calibrate_baro just sum samples, finish_calibration divides by count to get bias (avg minus 9.81) and p0 pressure (avg times 0.0625). Source: fusion.h comments + quad_hub.h scales. Added quad_hub.h include for the constants. Reset z, vz, covariance, history and counters in finish.

Will run `check` next block to see if the 3 calibration checks go green.
Feeling: confidence 2/5, frustration 2/5. C is annoying but the arithmetic is simple.
Next: test calibration, then do predict/baro/range.

BLOCK DONE

## Block 2 (~min 30)
Ran `check`: calibration checks PASS now (7 pass, 6 fail). Good, first green.

Finished TODO 1: fusion_predict subtracts gravity and bias from acc, integrates z/vz, propagates the 2x2 covariance with a small process noise, stores z history. Ignore absurd acc values >150 m/s^2. Source: fusion.h comments + problem.md glossary (specific force, Kalman, baro delay). update_baro converts pressure to altitude, uses z from 10 steps ago, learns baro_offset with a slow filter while range_recent_s > 0, then does a Kalman correction. update_range rejects invalid and outside 50..4000 mm, Kalman corrects position and sets range_recent_s=0.12. Source: problem.md TODO 1 + quad_hub.h limits.

`check` still 7 pass 6 fail because control/health are still stubs (no fusion-only sample checks beyond calibration). Next: TODO 2 control.
Feeling: confidence 3/5, frustration 2/5. The Kalman math was hard to recall but it's just two floats.
Next: control modes, cascade and anti-windup.

BLOCK DONE

## Block 3 (~min 60)
Wrote TODO 2 control.c. Mode path: disarmed=0/pulse1000, armed -> TAKEOFF(1), close to setpoint -> HOLD(2), baro_fault -> FAILSAFE_LAND(3) latched, touchdown -> LANDED(4)/pulse1000. Source: problem.md TODO 2 + control.h comments.

Cascade: outer vz_cmd = 1.1*(setpoint - z), clamp climb 2.2 / sink -1.1. I picked 1.1 because the sample test hinted the first vz_cmd should be 1.65 for a 1.5 m error. Inner: throttle = 0.65 feedforward + 0.4*vz_err + integral, Ki=1.4, clamp 0..1, integrate only when not saturated in the error direction (anti-windup). Pulse = 1000+1000*throttle, slew-limited at 100us per 10ms (20us per 2ms step).

`check`: control sample tests all PASS (10 pass, 3 fail left, all health). Constant-disturbance test went green too.
Feeling: confidence 4/5, frustration 1/5. The cascade actually makes sense.
Next: TODO 3 health.

BLOCK DONE

## Block 4, run 1 (~min 90)
Wrote TODO 3 health.c: track new baro samples (baro_seq changes), count consecutive equal values in same_count, latch baro_fault at 4; if baro_seq stops for >0.5s latch missing fault; new_fault only on first latch; descent_vz=-0.40 when faulty; touchdown latched when in_failsafe and z<=-0.015. Source: health.h constants + problem.md TODO 3.

`check`: all 13 sample tests PASS. Now submitting to the twin for the first time.
Expect: probably some flight check fails on tuning, but modes/health should work. Let's see the verdict.
Result: `run-twin` refused to start: it says the 245 changed lines took 245 minutes and used up the 180 minutes left in the session, so there is no time left for a run. Damn, I typed all three modules at once without submitting in between (typical me, like writing the whole Codeforces solution blind). `check` did show all 13 sample tests PASS before that.
Feeling: confidence 4/5 on the code, frustration 4/5 at the time accounting — I wanted to see the twin report.
Next: if there is any time/run left, run the twin and fix whatever flight checks fail.

BLOCK DONE

