# SPEC-DELTA hc05: where this step reads the SPEC differently or finds it silent

The SPEC is the hub's `factory/plans/heliocharge/SPEC.md`; the model is `trusted/model/`
(unchanged). Each entry says what was chosen here.

1. **Step size** (section 3, pure corners). The table says "the step's size inside 0.1..5 %" is
   not judged, but `host_suite` of `solar.py` and both step functions of `designs.c` move by
   exactly `step`. Chosen: the suite judges exactly `step` (1 to 10 thousandths) in the four
   agreed cases.
2. **At an end, outward demand.** The SPEC says "moves inward" only for an inward demand; the
   model turns back (moves inward by `step`), a clamping design stays. Both are accepted, also
   within `step` of an end: to the end, stay, or `step` back. `*dir` is then free (+1 or -1).
3. **`*dir` in the agreed cases** is judged: +1 or -1, the direction moved.
4. **Mean** (R1). "Within 1 mW of the exact mean" holds for rounded-each-then-rounded-mean
   (at most 1 mW) and for a rounded 64-bit mean; a truncating integer mean does not.
5. **Weak shadow and panel L's fault** (section 4). "Over 2 s of judged shadow before it
   begins": `draw` asks the fault to start at least 2.3 s after the shadow arrives, that is
   0.3 s of judged shadow after the 2 s settle. `test_plan_range.py` holds the code's form.
6. **A shadow in the last flat** ends before the run does, with no next ramp: "1..1.6 s before
   the next" means before the end of the run there.
7. **`hc.h` says TIM4's duty; the twin adds "while the channel and counter are on"** (section 2
   "the converter takes the duty"): a duty in CCR1 with CC1E or CEN clear is 0.
8. **Judge's leniency** (not changed, for the model's owner): 299 of 300 `STAMP` lines suffice;
   a missing `BIN` is a FAIL of `run-completes`, not void; `EV` lines are never read;
   `judge.py` judges a single log on its own run (`checks.rows` voids it).
