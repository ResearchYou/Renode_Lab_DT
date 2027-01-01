# Hint ladder: UnderDeck, level 3

Converted from `docs/hints.md` of the `ud20` image (the same texts, one heading per hint; the note for every level is the last hint).

## Hint 1: what fails first

Six checks of the sample suite fail with the starter: three about the calibration, one about the prediction, two about the barometer. Start with the calibration: sum up the samples in the struct's calibration fields and divide in `fusion_finish_calibration`. Check the units: the accelerometer gives mm/s², the barometer 1/16 Pa.

## Hint 2: prediction

Acceleration minus gravity minus bias, integrated once for the speed and twice for the altitude. Fly with this alone and look at your estimate in the report: it drifts. That drift is what the other sensors have to remove.

## Hint 3: a correction moves two things

An altitude measurement that differs from the estimate says something about the altitude and about the speed. Correct both, the speed with a smaller gain. Fixed gains are enough; a Kalman filter computes them from the noise figures in the statement.

## Hint 4: trust each sensor as much as it deserves

One barometer sample is wrong by 0.34 m, one rangefinder sample by 0.01 m. If the throttle is noisy, the barometer's gain is too high. If the altitude is off for seconds after the train, it is too low.

## Hint 5: above and below 4 m

Above 4 m only the barometer knows the altitude, and its zero is the average of about fifty noisy samples. While the rangefinder sees the water you can measure how far the barometer is off, and use that later.

## Hint 6: after the fault

`fusion_set_baro_enabled(…, 0)` must stop every effect of the barometer, including the learning of its offset. From then on the estimate runs on the accelerometer alone until the rangefinder sees the water again. An error of the bias shows here first.

## Hint 7: a failed flight

The report's line names the value, the time and the limit. Go to that time in the plots: first compare your estimate with the true altitude, then the altitude with the set point, then look at the throttle. The seed in the report repeats the flight.
