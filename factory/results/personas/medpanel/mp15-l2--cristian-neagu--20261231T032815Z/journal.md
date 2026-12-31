# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Doing: read the statement once (not rereading), saw the TODOs in medpanel.c. Pure functions already pass on host, so I left mp_pure.c alone. Added hysteresis thresholds, 100 ms qualification per condition, active/latch bits, ack clears latches, silence 2 s deadline, lamp = any annunciated, buzzer half-period by priority. Copied the pattern from the existing key/debounce structure.
Expect: onset/hysteresis/spike/latch/ack/silence/resound/buzzer/lamp mostly green; maybe off-by-one somewhere.
Result: 36/36, all 17 checks green on the first run. Build and host tests fine.
Feeling: confidence 5/5, frustration 1/5. Nice, leaderboard points, back to pizza.
Next: done.

BLOCK DONE