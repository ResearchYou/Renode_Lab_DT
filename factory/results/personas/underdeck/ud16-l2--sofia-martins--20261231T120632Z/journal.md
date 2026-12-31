# Journal of Sofia Martins

## Block 1, start (min 0)
Reading problem.md carefully. Things I note:
- `BARO` seems to mean barometer; `BARO_SEQ` is its sample counter, `BARO_P` its pressure value.
- `HEALTH_STUCK_SAMPLES` = 4 is defined in health.h, but problem says "4 more times after it was first read" and "three repeats are not a fault". So I count repeats after the first reading: repeat 1,2,3 OK; repeat 4 = fault. That matches "three repeats are not a fault" and "four more times" (4 repeats).
- Ambiguity: the flight table says stuck from 30.5 to 52, missing from 32 to 52, but later says each flight draws its fault time. I will assume the fault can start at worst at 52 s when altitude is 2 m, or 36 s when altitude is 6 m. To land by 60 s from 2 m in 8 s needs more than 0.26 m/s (6 m in 24 s is the same 0.25 m/s). The real speed overshoots the command by ~0.1 m/s, so command -0.30 m/s should give ~0.40 m/s real -> 2 m takes ~5 s and 6 m ~15 s.
- Touchdown at z_est <= -0.015 only in failsafe; disarm and latch.
- Missing: BARO_SEQ unchanged for more than 0.50 s. Slow baro pauses 0.46 s, so 0.50 threshold distinguishes (0.02 s margin = 10 IMU steps).

Plan: implement health.c (new sample, stuck, missing, latch, descent, touchdown), then `check`, then `run-twin`.

## Block 1, before run 1 (~min 12, charged 26 min because 39 typed lines)
Did: wrote health.c with repeat counter (fault at 4 repeats), missing timer >0.50 s, latched flags, descent -0.50 m/s above 1 m and -0.30 m/s below 1 m, touchdown when failsafe and z_est <= -0.015.
Check: all 15 sample tests PASS.
Expect: both flights should detect the fault and land; worried about touchdown speed and whether -0.50 m/s causes overshoot >0.8 m/s or bounce.
Feeling: confidence 3/5, anxiety 3/5 (the fault-time wording is still ambiguous).
Next: run-twin and read report.

## Block 1, after run 1 (~min 16)
Result: run-twin PASS 16/16, 30/30 points. Host suite 48/48. Faults: missing last sample 45.140 s -> FAILSAFE_LAND 0.500 s later; stuck fault 50.439 s -> 0.081 s later. Landings 50.925 s and 55.832 s, touchdown ~0.30 m/s, fastest descent 0.525 m/s, slowest 0.291 m/s, bounce 0.
Feeling: relieved and happy, confidence 5/5. The altitude-dependent descent (-0.50 above 1 m, -0.30 below) worked: fast enough to meet the 60 s deadline even with a fault near 50 s, gentle enough at touchdown.
Note for the lab: the flight table wording "30.5 to 52" for the stuck barometer was ambiguous to me (interval of the fault being stuck vs range of fault time). Seeing the actual fault at 50.439 s confirmed the fault time is drawn late.
BLOCK DONE