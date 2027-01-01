# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, and the three firmware files. The spec is self-contained and unusually precise: it gives the exact pure-function formulas, the trapezoid shape, the reversal pause rule, and the ENABLE/first-interval trap.
Plan:
1. Write the five pure functions from the formulas in problem.md (source: problem.md "The pure functions"). Use integer fixed-point sqrt for the interval so the code does not depend on libm on device.
2. In slidestage.c set TIM2 at 1 us (PSC=83), one timer interrupt per step that emits the rising edge (drive low immediately after; falling edge timing does not matter per problem.md), schedule the next interval from ss_interval_us. Enable high only around the move; wait interval(0) from EN rise before the first step; wait until 20 ms after the last pulse on a reversal; answer refused/zero-move immediately. Main blocks on a semaphore so idle stays high.
Hardware-vs-twin notes for mentors: real drivers need a minimum STEP high time (typically ~2 us) and DIR setup time (typically ~5-20 us); twin reads DIR at the rising edge with no lead time and ignores falling-edge timing.
Check: pure functions 24/24 (logs/check-01.log).
Wrote slidestage.c with TIM2 1 us tick, one interrupt per step, EN only around the move, 20 ms reversal wait and blocking-sleep main.
Expect: host-tests green; run checks close to 25/25. Second-guessing: I drive STEP high then low in the same ISR; on real hardware I would keep a real pulse width, but the spec says the falling edge time does not matter. Also unsure how the twin handles a timer interrupt with ~20 us quantum; watch for LOST accel/speed.
Result: run 1 (logs/run-01.log) passed 25/25, all 13 checks green; 114/114 host cases. No LOST steps, deadline/pause/idle all green. Feeling: confidence 5/5, satisfaction 5/5.
Notes for mentors:
- Students will stumble on the pure-function rounding (ties in steps_to_um, integer sqrt for v_peak) and on the first-interval rule from ENABLE, plus the 20 ms pause measured from the last pulse of the previous move (not from the new REQ).
- The idle check punishes any busy-wait loop; k_sleep/K_USEC and a semaphore from the timer ISR are needed.
- Realism notes: DIR read at the rising edge with no setup time, STEP falling edge ignored, ENABLE allowed to drop immediately after the last pulse at 100 steps/s. All plausible for a bench model; on real nRF/STM32 drivers I would hold STEP high >=2 us and DIR setup >=5 us, and power-enable the driver with a settle delay. The spec saying ENABLE must be high at every pulse is realistic, but allowing arbitrary interrupt latency quantised to 20 us while judging acceleration on 20 ms windows is a bit generous; real chopper drivers are less forgiving.
- Renode itself was invisible; no issues with the twin.
BLOCK DONE