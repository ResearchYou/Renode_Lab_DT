# Journal of Darius Stan

## Block 1, start (min 0)
Read problem.md examples and skimmed the rules. The starter is level 1, there are TODO(level 2) marks in medpanel.c. The pure functions (mp_pure.c) already look done, I'll leave them alone.
Feeling: confidence 2/5, frustration 2/5. This is way more text than a Codeforces statement. The examples E5/E6 are the only part that made sense: alarm stays on after clear until ack, silence mutes 2 seconds then beeps again.
Next: code the alarm states straight into mp_app, try run-twin/check early.

## Block 1, run 1 (min 39)
Doing: added active/latch arrays, 100 ms qualification timers using the clear thresholds from the table (source: problem.md "The conditions"), ack clears latches, silence sets a 2 s deadline only if something is annunciated, buzzer toggles every 100/250/500 ms by priority, lamp whenever annunciated.
Expect: some checks green, probably buzzer/latch issues.
Result: 36/36 first try, all 17 checks passed. I even had to cram the code to fit the 40-line block allowance, that typing meter thing is annoying.
Feeling: confidence 5/5, frustration 1/5. Cool sim, honestly. Way too much text in problem.md, the examples were enough.
Next: done, write feedback.
BLOCK DONE

