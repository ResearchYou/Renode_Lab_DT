# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 29)
Done: read the starter first like I always do, then skimmed problem.md. Filled in all five level-2 pieces in one go: BMCA ordered comparison + 16-entry master table with 1.5 s timeout, per-direction median filter (window 9, each direction has at most 2 late in 8 so median stays clean), asymmetry subtracted in the offset, Holdover quality with a flag, and servo_hold returning integral_ppb (the learned crystal error, not the last rate with the proportional term).
Expect: build and sample tests green, simulation should mostly behave like level 1 except congestion/thermal/holdover. Uncertainty: median warmup threshold (I return false until 5 samples) and whether 1.5 s master timeout is okay.
Note: `check` is not available in this lab, so must use run-twin.
Feeling: confidence 4/5, annoyance 2/5 that there is no separate quick test.
Next: run-twin.

## Block 1, after run 1 (~min 30)
Result: build, 115/115 host tests, trusted inputs, run-completes PASS. Simulation FAIL: all nodes never LOCKED, offsets printing ±50 us swinging every second, rate hitting ±200k ppb. Host suite green means bmca/masters/filter logic matches the reference, so it is not a correctness bug in the median itself — the loop is oscillating.
Diagnosis: the median window (9 samples = ~1.1 s, feedback lag ~0.5 s) plus the fast level-1 PI gains (kp 2.8, ki 2) leaves no phase margin. Hint list even says "it swings since the filter is in". Also I can shorten window: the constraint is 2 late in any 8 of one direction, so a 5-sample per-direction median still has at most 2 late and 3 clean, and cuts delay in half.
Plan next block: FILTER_WIN 5, lower gains (kp 1.5, ki 1), rerun. Annoying: STM32/PID tuning I know, but the simulator gives only a 1-second print, like debugging with a broken oscilloscope.
Feeling: confidence 3/5, frustration 3/5. Note to self: should have expected loop delay destabilizes a PI.
BLOCK DONE

## Block 2, before run 2 (~min 31)
Doing: FILTER_WIN 5 (still 2 late max per 8 per direction, median clean), KP 1.5, KI 1.
Expect: oscillation gone, lock in a few seconds, thermal within 1 us. If still marginal I may drop KI or check filter pairing.
Feeling: confidence 3/5, frustration 2/5.
Next: run-twin.

## Block 2, after run 2 (~min 34)
Result: 31/31 PASS, all 15 checks green. Lock at 5.97 s, worst quiet error 0.041 us, thermal 0.289 us, holdover error 0.462 us, recovery 1.96 s. Host suite still 115/115.
Feeling: confidence 5/5, satisfied. The retune was exactly the issue — delay in the median loop killed the level-1 PI margins; shorter window 5 and slower gains fixed it. Annoyed that the lab hides its native tests behind a full 50 s twin run, and that the only signal while tuning is a once-per-second UART print. Still: Zephyr/C beside no STM32 HAL, devicetree never touched, but the task is done in two runs and zero hints.
BLOCK DONE