# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once and the three given modules (`fusion.c`, `control.c`) plus `health.h` and the sample tests. Notes:
- `health.c` only. Stuck rule: 4 repeats (5 equal samples) after the first read, while `BARO_SEQ` still advances; slow baro repeats each value 4 times total (3 repeats) so it must not trip. Missing: `BARO_SEQ` static for strictly more than 0.50 s; slow-baro pauses are 0.46 s so OK.
- Failsafe descent: constant -0.32 m/s sits in the 0.2..0.8 band, with ~0.1 m/s overshoot gives ~0.42 m/s touchdown (limit 0.5) and 6 m takes ~19 s, landing well before 60 s from fault at ~30.5-32.5 s. The spec hints altitude-dependent command, but constant -0.32 meets both the sink band and the time budget; will check the flight report.
- Touchdown only while `in_failsafe`, at z_est <= -0.015, latched; disarm mirrors touchdown.
- Realism note for later: in a real quad a baro jammed at a constant *value* while its counter runs is a plausible bus/register fault; a 50 Hz sensor giving each sample 4x with 0.46 s stalls is odd but plausible for a slow IIR/oversampling FIFO. Rangefinder only valid below 4 m means the baro fault above 4 m leaves inertial dead-reckoning with a bias up to 0.3 m/s^2; the given fusion handles that.

Writing health.c, then run the native sample suite with `check` before spending a twin run.

## Block 1, check 1 (~min 2)
Result: native sample suite 15/15 PASS, clean -Wall -Wextra -Werror build. Stuck/missing flags and touchdown pass.
Feeling: confidence 4/5. The graded suite exercises 3 vs 4 repeats and exact timing; my thresholds follow the wording.
Next: first twin run to see flight checks, especially failsafe-landing timing and touchdown speed.

## Block 1, run 1 (~min 5)
Before run: health.c has 4-repeat stuck threshold, >0.50 s missing timeout, latched fault, constant -0.32 m/s descent, touchdown only in failsafe at z <= -0.015 m.
Expect: host suite already green; flight checks depend on control/fusion and failsafe timing. I expect touchdown speed ~0.32-0.42 m/s, landing before 60 s, no false fault from the slow baro.
Result: PASS, 30/30 points, 16/16 checks, seed 897396128/897396129. Missing fault detected 0.500 s after last sample, stuck fault at 0.090 s; landings at 52.4 s and 54.5 s; touchdown speed 0.323 and 0.319 m/s; descent 0.307-0.359 m/s. Slow baro and its hiccups caused no false fault on either flight.
Feeling: confidence 5/5, satisfied. No hints needed.
Mentor notes / realism:
- The starter control/fusion are already well tuned; almost all the work is the ~50-line health module. Students will mostly trip on the stuck-vs-slow baro distinction: slow baro delivers each value 4 times total (3 repeats) with 0.46 s pauses, so the thresholds 4 repeats and >0.50 s are deliberately tight against the noise. Easy to misread "HEALTH_STUCK_SAMPLES 4" as 4 equal samples total instead of 4 repeats after first (would false-trip on slow baro). Worth explaining.
- Missing timeout detection measured exactly 0.500 s from last sample, comfortably inside 0.39-0.67 s. One 2 ms step of margin is thin but deterministic here; a real 50 Hz driver with a 0.46 s dropout would need jitter margin documented.
- Twin realism: barometer fault at arbitrary 35.3 s in the stuck flight, and fault behavior (value frozen with counter running; sequence frozen) matches plausible I2C/BUSY-stuck or FIFO-stall failures. The 52-54 s landings leave ~6-8 s battery reserve; a 0.26 m/s command would have been borderline for late faults as the statement notes, constant -0.32 is the safe simple choice. No altitude-dependent profile needed.
- Fused dead-reckoning after the baro is excluded held well enough to land on the platform (touchdown speed ~0.32 m/s, no bounce), though a real drone with up to 0.3 m/s^2 accel bias would drift more than this plant; the given fusion's 0.18 m/s^2 sigma plus periodic range updates below 4 m flatters the estimator. Mention that students should not expect this accuracy on hardware without the rangefinder.
- The 15-test sample suite plus 48-check host suite give immediate feedback; the report's measured-vs-limit lines are clear. Total time ~5 minutes of character time including reading.

BLOCK DONE

