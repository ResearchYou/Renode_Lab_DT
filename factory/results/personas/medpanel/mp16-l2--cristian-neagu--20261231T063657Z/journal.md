# Journal of Cristian Neagu

## Block 1, before run 1 (~min 8)
Skimmed problem.md once. Starter has TODO(level 2) in medpanel.c; pure functions probably already pass. Wrote the whole level 2 state machine in one go: per-condition 100 ms trip/clear timers with hysteresis thresholds, latch bits, ack clears all, silence 2.0 s, buzzer half-period by priority with a running toggle flag, lamp on annunciated. Expect build/host pass and most alarm checks green; probably some edge timing issue somewhere.
Feeling: confidence 3/5, boredom 2/5, at 2 a.m. just want green checks.

## Block 1, after run 1 (~min 32)
Doing: compacted the code to fit the block typing allowance, then ran the twin.
Result: 36/36, 17/17 checks green on the first real run. Host 220/220, simulation reached 20.7 s.
Feeling: confidence 5/5, happiness 5/5. One shot, leaderboard points, pizza time.
Next: nothing, done.
BLOCK DONE