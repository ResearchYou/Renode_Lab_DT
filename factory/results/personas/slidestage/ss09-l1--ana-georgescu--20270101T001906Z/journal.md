# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md end to end once. Straightforward: five integer pure functions, trapezoid generator, TIM2 1 us ISR toggling STEP. Limits 100/1900/20000 with margin over rotor 115/2090/23000 — looks sane for a stepper lab. The harness API (ss_bench_answer callable from ISR) is clean. One unrealistic bit: "first interval counts from rising edge of ENABLE" and DIR needs no lead time — real drivers want DIR setup time (typically ~20 us) and ENABLE needs a few ms to settle. Noted for mentor notes; the twin intentionally simplifies.

Plan: write ss_pure.c now, run `check`. Then slidestage.c.

## Block 1, before run 1 (~min 38)
Pure functions pass 24/24 host cases (integer fixed-point sqrt, no libm dependency on target). Wrote slidestage.c: TIM2 at 1 us, ISR emits pulse and reschedules from ss_interval_us; ENABLE kept high after ss_start (12 ms settle), 20.5 ms busy-wait on reversal, zero-move answered at once, soft limits checked before any pulse, position tracked in steps and converted with ss_steps_to_um. Typing came to 152 lines (I rewrote the interval function to drop math.h) — charged ~38 min. Will keep later edits tiny.
Expect: build, host-tests, answers, soft-limit green; possibly no-loss/pause/deadline straight away. Risk: TIM2 IRQ number/clock on this Zephyr board, ENABLE back-off semantics.

## Block 1, after run 1 (~min 40)
Result: 23/23, 12/12 checks, first run. 16.9 s wall / 16 s CPU vs 410 s budget. Seed 509700076. No hints used.
Feeling: confidence 5/5, satisfaction 5/5 — clean lab, statement was precise enough to implement without guessing.
Mentor notes:
- What students will struggle with: integer conversion rounding (ties in steps_to_um, no ties in um_to_steps); getting interval rounding right without libm on target (I used fixed-point sqrt <<32); zero-step moves answer within 1 ms; and the reversal pause must be measured from last STEP pulse plus the first-step interval — easy to forget either.
- API realism: DIR needs no setup time and the "first interval counts from ENABLE rising edge" is a simplification. Real drivers want ~20 us DIR setup and 1-10 ms ENABLE settle. Also the canonical interval table ends a move at v(k+1)=223 steps/s while start-stop is 100 — on real hardware you'd keep the last step near 100 steps/s or add a dwell before disabling; keeping ENABLE high masks it here.
- Lab quality: good, realistic timing math, useful host suite. Would adopt.

BLOCK DONE