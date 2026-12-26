# Journal of Andrei Ionescu

## Block 1 (~min 5)
Read the starter first, then skimmed problem.md (source: problem.md "Your task"). The whole thing is four stubs in control.c; bus code is already done and looks fine. Wrote all four functions in one go: pump hysteresis with overtemp override, PI with anti-windup per the pseudo-code, latched turbidity interlock with 2 s calm timer, alarm word/state. Used double for the PI maths because I don't trust float rounding on the 1 mL/h tolerance.
Expect: host sample tests pass.
Result: check green, all five control samples and modbus pass first time. Block cost says 34.3 min already (120 typed lines over the 105 pace — whatever, the toolchain is slow). Feeling: confidence 5/5, mild annoyance at the typing meter.
Next: run the twin and see the real 30 s scenario.

## Block 1, run 1 (~min 39)
Result: twin run passed everything — 47 of 47 points, all 12 task checks, 29/29 checks PASS. Chlorine 89% in band and settled at mean 79.2 in 21.0..24.5 s; anti-windup held (36 mL/h); interlock closed in 33 ms and reopened only after the 2 s calm window; pump cycling 4 starts, no overtemp. Only note: failsafe-dose had 4/15 samples off 180 before 10.0 s (the first one at 9.00 s was 53 mL/h because the fail-safe hadn't propagated yet), but it's inside the 1.0 s start allowance and passed.
Feeling: confidence 5/5, very pleased — first try, done in under 40 minutes. The starter bus/scheduler code is solid; the Zephyr devicetree/west side was invisible from here, just a `run-twin` black box. As for the task itself, the four-function core is almost too textbook for an STM32/automotive guy; the hand-holding pseudo-code for the PI made it mechanical. If this is what a "lab" is, fine, but I wouldn't put it on a CV as Zephyr experience — I never touched a devicetree or Kconfig or west.
Next: nothing left to control. Session done early.

BLOCK DONE