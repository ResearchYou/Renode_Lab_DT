# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 12)
Started from the starter code, as usual: read main.c, mp_io.c, medpanel.c, then skimmed problem.md for the numbers. Level 1 code is straightforward polling; the TODO(level 2) marks are clear enough. I added per-condition state with active/latch and a 100 ms qualification timer on both edges (trip via mp_alarm_true, clear via the clear thresholds 400/40/45/25, inclusive), latch set on active onset, ack clears all latches, silence mutes the buzzer 2.0 s while annunciated, and a buzzer toggling at 100/250/500 ms half-period from the displayed priority. Wrote it all in one go without compiling first — let's see what the twin says.
Feeling: confidence 4/5, not worried about the C, slightly annoyed I have to guess how Zephyr/Renode here behaves.
Expect: build and host tests green; most alarm checks green, maybe a timing edge or two.
Next: run-twin.

## Block 1, after run 1 (~min 28)
Result: 36/36, 17/17 checks green on the first run. Took some time because I typed everything before compiling (112 lines, over my 70-line pace — the harness charged 32 minutes for the block). Host suite 224/224. Renode ran 20.7 s virtual in 13 s wall, busy ~0.7%.
Feeling: confidence 5/5, very satisfied. The C logic is nothing special — a per-condition pending timer with hysteresis on both edges, latch bit, ack clears all, silence deadline, and a priority-indexed buzzer half-period. No fighting the toolchain once the code was written; Zephyr is hidden behind the given mp_io.c anyway.
Next: none, lab passed. If I had more time I'd clean up the duplicated threshold tables (mp_pure.c has TRIP and I copied CLEAR/IS_HIGH into medpanel.c because mp_pure.h is fixed).
BLOCK DONE