# Journal of Ana Georgescu

## Block 1, run 2 (~min 6)
Read problem.md completely once, skimmed firmware. Implemented the five level-2 pieces:
bmca_compare field order (p1, class, accuracy, variance, p2, gm id), masters table with a
2.0 s announce timeout (one lost announce is a 1.0 s gap; HOLDOVER must be by 2.5 s),
filter with 8-sample median and minus asymmetry, servo_hold returning integral_ppb (the
proportional term is just the last offset's noise), quality_lost returning HOLDOVER only
if locked.
Expect: host suite passes; simulation checks will show what the PI and lock thresholds do.
Result: host suite 115/115 green. Simulation: all three nodes never LOCKED; offsets swing
±25 us between samples (rate commands ±150-250k ppb, saturated at hardware 200k limit).
Feeling: confidence 2/5, frustration 2/5. The 8-sample median works against late messages
but adds ~0.44 s of phase lag in the feedback loop, so the level-1 PI gains now oscillate.
Also each start_over/step costs 8 samples (1 s) of open-loop drift before the filter outputs.
Next: deal with the filter phase lag and the warm-up after reset; retune or reduce lag.
## Block 2, run 3 (~min 32)
Doing: keeping the 8-sample median (it is what makes late messages harmless) and retuning
the PI gains down for the added loop delay: Kp 2.8 -> 1.0 /s, Ki 2 -> 0.6 /s^2.
Expect: host suite may complain if it checks the exact old rate formula; simulation should
stop swinging and track thermal with ~330 ns ramp error.
Result: host suite still 115/115 (gains not checked exactly), but simulation still bad;
I realised KI in the starter formula is the gain per second, not per sample: KI=6 meant
Ki=6/s^2, so the integral wound up to millions of ppb.
Feeling: confidence 2/5, irritation 3/5 at my own slip.
Next: fix the KI scaling (KI_X10/10), keep Kp=1.0, Ki=0.6, rerun.
Result: with KI_X10/10 all 15 checks pass, 31/31. Worst locked error 0.512 us, thermal
0.440 us, holdover 0.389 us, recovery 1.10 s. Host 115/115 still green.
Feeling: confidence 5/5, satisfaction 4/5. Notes for mentors: level-1 servo gains
(Kp=2.8, Ki=2) are unstable once the 8-sample median filter is in the loop (hint topic 13);
students will need to understand the filter delay or they will see the clock swing forever.
Also worth explaining KI in the starter formula is already per second despite the
SAMPLES_PER_S divisor. Renode register stub and timing look coherent; one 85 s run takes
~49 s wall (CPU 51 s).
Next: write feedback.

BLOCK DONE

