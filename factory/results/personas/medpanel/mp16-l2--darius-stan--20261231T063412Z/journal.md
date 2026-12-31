# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at the examples and the score table. The starter passes 14/36 and has TODO(level 2) spots. I'm going to read medpanel.c and just fill those spots like the where-to-start list says: 100 ms timer + hysteresis, latch, ack, silence, buzzer pattern, lamp. I know Python logic, C syntax is mostly the same for ifs. Using the `any`/`annun` idea from the statement.
Plan: put state globals, clear thresholds (400/40/45/25), qualify each condition with a timer, latch on onset, ack clears latches, silence sets deadline now+2s, buzzer toggles at 100/250/500 ms, lamp = any annunciated.
Feeling: tired but this looks doable, like a judge problem with a long statement.

## Block 1, run 1 (~min 34)
Doing: filled all the level 2 TODOs in medpanel.c in one go (timers, latch, ack, silence, buzzer toggle, lamp) (source: problem.md "Where to start" + "The rules").
Expect: most checks green, maybe buzzer timing off.
Result: 36/36, all 17 checks pass on the first submit. Cool.
Feeling: confidence 5/5, surprise 4/5. Barely felt like C, it was just ifs and timers.
Next: done, session over.

BLOCK DONE