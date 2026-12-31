# Journal of Ioana Popescu

## Block 1 (~min 0-34)
Read problem.md top to bottom. It is long, I had to reread the rules section. The starter already passes the 21 host cases. I added per-condition 100 ms qualification with the clear thresholds (source: problem.md "The conditions" table), latches set at onset, ack clears all latches, and the lamp on when anything is annunciated. I did not do the buzzer pattern and silence yet.
Expect: build and host-tests still green, spike and maybe hysteresis/lamp pass, onset/buzzer/silence still red.

Result: score 23/36. host-tests, encoder, step, status, priority, hysteresis, spike, lamp all green. Failures are all about the buzzer: onset, latch, ack, resound, buzzer. Silence passed only because the lamp/display are right and the buzzer never turned on.
Feeling: confidence 3/5, frustration 2/5. Good progress, but of course it complains the buzzer is silent. Nu inteleg why silence passed with no buzzer; probably it only checks no ON edge during the mute window.
Next: add the buzzer toggling at the priority half-period and the 2.0 s silence deadline.

## Block 2 (~min 34-71)
Doing: added buzzer pattern at half-period 100/250/500 ms for H/M/L and silence for 2.0 s on key 0 while annunciated (source: problem.md R10-R12). Buzzer starts ON when annunciated and toggles; resound turns it on when silence deadline passes.
Expect: onset, latch, ack, resound and buzzer go green.
Feeling: confidence 3/5, a bit rushed because I typed 46 lines and the allowance is 50.

Result: run 2 passed 36/36, all checks green! The buzzer logic worked on the first try. Silence passed too.
Feeling: confidence 5/5, relieved, honestly a little surprised it worked with no compiler errors.
Next: done, write feedback.

BLOCK DONE