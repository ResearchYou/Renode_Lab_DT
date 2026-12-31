# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first: mp_io.c, medpanel.h, mp_pure.h, the test suite, then skimmed problem.md.
Zephyr project, never touched Zephyr before but the harness hides all of it (just mp_display_write,
mp_pump_read, mp_sleep_us). This is basically bare-metal polling with a display. The pure functions
are trivial from the spec table. I'll knock those out first and run the host suite.

Doing: writing the five pure functions in src/mp_pure.c (source: problem.md "The pure functions", mp_pure.h).
Expect: host suite passes.
Result: 21/21 pass first try. Debounce timing and decode table straight from the spec, no surprises.
Feeling: confidence 5/5, frustration 1/5. Straightforward so far.
Next: write mp_app in medpanel.c — poll the plant and inputs every 10 ms, render both rows,
debounce the push, decode the encoder. I'll write it all in one go and run the twin.
BLOCK DONE

## Block 2, start (~min 20)
Doing: wrote the whole panel loop in medpanel.c. Decode encoder in the input IRQ callback so no
edge is missed and bounce cancels out in the signed sum; push debounced with mp_debounce_step
(30 ms) in the 10 ms poll loop. Display rows written only when text changes. Alarm row from
mp_alarm_true/mp_priority.
Expect: build and all checks green on first twin run.
source: problem.md "The display", "The conditions", "The rules" (R1/R2/R3/R15).
Result: PASS 17/17 on the first run. All nine checks green: build, host tests (231/231),
trusted inputs, run-completes, encoder, step, status, alarm, priority.
Feeling: confidence 5/5, frustration 1/5. Done in one run. The Zephyr side was hidden well
enough that it felt like a bare-metal polling loop; I barely touched Zephyr itself.
Next: nothing left, session passed. Write feedback.
BLOCK DONE