# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first. It is small: exchange and ptp_msg look complete, five TODOs in filter/bmca/servo/quality. Skimmed problem.md after. This is PTP BMCA + a min-delay filter + holdover, nothing exotic. Implemented bmca_compare (lexicographic on priority1, class, accuracy, variance, priority2, identity), masters table with 1.5 s timeout keyed by source, and a 4-sample window minimum filter with asymmetry subtracted (source: problem.md sections 2-4, test_samples.c comment). Clean samples are used directly to avoid filter lag. Still to do: servo_hold and quality_lost. Expect the node picks masters correctly but holdover/lock status wrong until I finish those.

## Block 1, run 1 (~min 8)
Run 1: build and trusted-inputs pass, host suite 113/115. Only hold-rate and lost-after-lock fail (not implemented yet), so bmca and filter host cases passed. Jetzt added servo_hold returning the integral term (clamped to +-200000 ppb) and quality_lost returning HOLDOVER if ever locked, UNSYNC otherwise (source: problem.md sections 1, 4; hint topic "twenty seconds alone"). Expect host suite all green and the twin checks to run now.
Feeling: confidence 4/5, annoyance 1/5; toolchain is actually terse like Keil's error list, not bad.

## Block 1, run 2 (~min 17)
Result: 31/31, all 15 checks pass. Host 115/115. Locked at 6.19 s worst node, largest error 0.149 us during warm-up, 0.138 us in congestion, 0.296 us in holdover, relock 1.82 s after return. No hints needed. Kept original PI gains; the 4-sample min filter with clean-sample bypass does not swing.
Feeling: confidence 5/5, satisfaction 5/5. Done in one block.
BLOCK DONE