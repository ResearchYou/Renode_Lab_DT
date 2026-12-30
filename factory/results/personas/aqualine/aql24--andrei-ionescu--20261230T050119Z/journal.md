# Journal of Andrei Ionescu

## Block 1 (~min 5)
Read the starter first: actions.c, sched.c, modbus.c, registers.h, then skimmed problem.md and test_control.c. Typical Zephyr/Modbus layout, the four stubs in control.c are the whole job. Wrote all four in one go: level hysteresis + overtemp stop, PI with anti-windup from the spec pseudo-code, turbidity latch with 2 s calm timer, alarm word from sched bits plus my bits, state follows latch/cl_valid. Used lroundf, hope -lm is there (it is in run.sh).
Expect: host tests pass on first try, maybe a rounding or alarm-change-call nit.
Result: check all pass first try (modbus and all 5 control tests). 111 typed lines, block says 31.7 min — my typing is slower than their pace budget, annoying, but fine.
Feeling: confidence 4/5, frustration 2/5 (the block-time charge for typing 111 lines is a bit harsh).
Next: run the twin now and look at the failing checks.

## Block 1, run 1 (~min 39)
Did: ran the twin with the same control.c unchanged.
Result: 47 of 47 points, 12 of 12 task checks pass on the first run. Level band 1012..1869 mm, chlorine 89% in band and 80..80 at 21.0..24.5 s, dose anti-windup 35 mL/h after F7, interlock closed in 31 ms and reopened 2.0 s after calm. Only tiny stuff in the detail: first dose during F2 was 54 mL/h at 9.00 s (allowed by the 1.0 s start allowance), and the re-open is 2.20 s after recovery.
Feeling: confidence 5/5, satisfaction 5/5. Zephyr devicetree/Kconfig never even came up because the starter is a plain C app; the simulated hardware just works. Bus master and scheduler were already written, so the lab really is just the four control functions.
Next: done. Everything green on run 1.

BLOCK DONE