# Journal of Andrei Ionescu

## Block 1, pre-run 1 (~min 12)
Skimmed the problem (the pure functions are already done by the starter, so nothing to do in mp_pure.c). Wrote the whole level 2 state machine into medpanel.c in one go: per-condition candidate with hysteresis using clear thresholds I took from the problem table (source: problem.md "The conditions": 400/40/45/25), 100 ms qualification timers, latch bits set at onset and cleared by ack, silence 2.0 s while annunciated, buzzer toggling at half-period (100/250/500 ms) with priority change restarting the pattern, lamp on whenever annunciated. This is the same structure I'd use for a debounced alarm supervisor on STM32, just polled at 10 ms.
Expect: maybe compilation errors on BIT() (does Zephyr include it here? kernel.h is not included in medpanel.c!).
Feeling: confidence 4/5, annoyance 1/5 that Zephyr isn't Keil.
Next: run-twin.
Result: build failed on BIT() not being defined outside Zephyr headers (medpanel.c doesn't include kernel.h). Exactly what I feared. Replaced BIT(c) with (1u << (c)).
Feeling: confidence 4/5, frustration 2/5 at the missing macro.
Next: run-twin again.
Result: 36/36, all 17 checks pass. First try after the BIT macro fix. The 10 ms loop with 100 ms qualification timers and 30 ms key debounce was comfortably inside every 400/500 ms deadline; buzzer pattern spacing stayed within the 25 % tolerance.
Feeling: confidence 5/5, happy but honestly a bit disappointed it was this easy — basically a debounced alarm supervisor with hysteresis, same as any safety state machine I'd write on STM32.
Next: write feedback.
BLOCK DONE

