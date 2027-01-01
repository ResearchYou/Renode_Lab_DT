# Journal of Darius Stan

## Block 1 (~min 10)
Looked at problem.md mostly at the tables/examples. Saw TODO(level 2) in medpanel.c: right now it just uses the raw alarm truth table. I replaced that with a per-condition active flag that needs 100 ms and uses the clear thresholds from the table (source: problem.md "The conditions": OCCLUSION 450/400, AIR 70/40, RESERVOIR 30/45, BATTERY 15/25). Left latch/buzzer/silence TODO for later. Not sure about the rest yet.
Expect: spike and hysteresis maybe green, alarm line shows qualified active only.
Before run: next.
Result: 19/36. build, host, encoder, step, status, priority, spike, hysteresis green. onset/latch/ack/silence/resound/buzzer/lamp red because I haven't added buzzer/lamp/latch yet.
Feeling: confidence 3/5, frustration 2/5. Cool, the threshold stuff worked first try.
Next: add buzzer and lamp and latch, then silence.

## Block 2, run 2 (~min 45)
Doing: added latch bit set when active turns on, ack key clears all latches, silence key sets a 2 s deadline when something annunciated, buzzer toggles at HALF_US for the shown priority, lamp on when any annunciated (source: problem.md R8-R13 and TODO comments).
Expect: most remaining checks green; maybe buzzer timing off somewhere.
Feeling: confidence 3/5, frustration 2/5. C pointers still weird but copy-pasting patterns works.
Next: run-twin.

Result: 36/36, all green! buzzer, latch, silence, lamp all passed.

BLOCK DONE

