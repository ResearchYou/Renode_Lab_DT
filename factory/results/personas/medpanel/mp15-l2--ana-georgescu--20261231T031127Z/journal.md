# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, plus all firmware sources. Starter is level 1: 10 ms poll on an absolute grid, debounced encoder/keys, raw mp_alarm_true driving row 1. Pure functions look complete and correct for the stated contract; I'll keep them. TODO(level 2) in medpanel.c: per-condition 100 ms qualification with hysteresis (trip vs clear), latch set on active onset and cleared by ack, annunciated = active || latch, buzzer toggling on shown-priority half-period, lamp on annunciated, silence key mutes for 2.0 s while annunciated, re-sounds on expiry.

Notes on realism for mentors: in real hardware you would not poll a medical panel at 10 ms in a main loop and decode quadrature in software with a 30 ms debounce (30 ms on A/B state would swallow fast detents); you'd use a timer/GPIO IRQ or the encoder peripheral, and debounce per line. Also buzzer pattern toggling in the main loop means tone is square-wave gated by software timing, not a PWM peripheral. The 500 us tick sleep also quantizes timing, fine here.

Plan: implement per-condition pending state machine (100 ms continuous trip to activate, 100 ms continuous clear to deactivate; band holds state), latch on onset, ack clears all latches, silence deadline, buzzer pattern timer, lamp. Keep loop 10 ms with mp_sleep_us. Expected: host tests untouched/green, all checks green after one run if timing is right.

## Block 1, before run 1
Done: medpanel.c now has pending[4]/active[4]/latch[4] with 100 ms qualification both edges and clear thresholds 400/40/45/25, latch set on onset, ack clears latches, silence 2.0 s only when annunciated, buzzer toggles at 100/250/500 ms from shown priority, lamp on annunciated. Typed 130 lines this block (over the 80 pace, costs 32.5 min instead of 20; noted, I'll skeleton more before typing next time).
Expect: build + host-tests green, qualifier checks (spike, hysteresis, onset, priority, latch, ack, silence, resound, buzzer, lamp) green; encoder/step/status unchanged.
Feeling: confidence 4/5, mostly worried about timing jitter of the 10 ms poll vs 100 ms half-period and whether ack/silence key mapping is 0/1/2 as starter implies.

## Block 1, after run 1 (~min 33 charged)
Result: 36/36, all 17 checks pass, first try. Renode ran 20.71 s in 12.6 s CPU, no timing complaints. No hints used, one run used.
Feeling: confidence 5/5, satisfied. The spec is unambiguous; the only tricky parts are keeping the three state machines straight (qualifier, latch, silence/buzzer) and making sure the parser-style checks see stable text.
Mentor notes for the room:
- What students will struggle with: the two independent timers per condition (trip 100 ms vs clear 100 ms) and that the band must hold both off and on; setting latch only at active onset (not raw trip); acknowledgement clearing latches but not active; silence press only when annunciated, and ack not ending silence; restarting the buzzer pattern cleanly after silence/priority change; row 1 must be rewritten whole because writes are partial.
- Realism comments: polling quadrature + all keys in a 10 ms main loop with a 30 ms debounce would be unusual on nRF52/Zephyr (GPIO IRQ/timer, or QDEC); I'd also expect the comparator/debounce in a timer callback. Software toggling PB5 for a "buzzer half-period" is plausible only if PB5 drives a piezo via a timer/PWM; as written it is a gated square wave whose pitch is unspecified, so students may ask why pitch is not graded. Also 500 us tick sleep gives 0.5 ms timing granularity, realistic enough for a 20 ms-class model but not for audio tone.
- Hint ladder: the starter TODO comments plus Where to start steps 2-5 are already a near-complete recipe; most students will not need hints past topic 2 unless they mishandle ack vs silence.
Next: nothing, done.

BLOCK DONE

