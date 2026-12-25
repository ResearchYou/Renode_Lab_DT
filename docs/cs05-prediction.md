# cs05: prediction for the orbit at 150:1, written before any number was changed (25 Dec, 22:49)

## Run length and wall time

| | today (100:1) | predicted (150:1) | Renode wall expected |
|---|---|---|---|
| level 1 | 60 virtual s | 47 virtual s | 89 s |
| level 2 | 124 virtual s | 86 virtual s | 164 s (seeds within 5 s of each other) |

Wall = 1.9 wall s per virtual s of level 2 (236 and 241 s for 124.3 s, `cs04-l2-ref`). With one
computer build (33 s) level 2 is about 197 s of the contract's 300 s. It could be worse than
1.9 per virtual s: the start of Renode does not shrink with the run.

## Bench time: keeps its length

The NOOP at 1.5 s; command set A (one every 0.7 s, 13 commands); the repeat of the refused command
(150 ms); the 2 s from the 55.0 report to rate script 1; both rate scripts; rate script 1's
debounce; command set B (10 commands, 0.7 s apart); the cut command, 300 ms hold, replay after
2.5 s and next command after 3.2 s; the ADCS gap, the silence 3 s later, the off time; the inrush
(+0.2 s), the 4.0 W second (+1.5 s), the latch-up (3.0 s of payload), its 2 s off.

## Orbit time: shrinks by 1.5

Sun 35.7 -> 23.8 s, eclipse 21.3 -> 14.2 s, the orbit 57 -> 38 s, charge and discharge rates
x 1.5, and with them the times of the trip at 39.5 %, of the reports of 54.5 and 55.0 % and of the
payload's first chance. The end of the first eclipse (8 to 10 s) is the phase the run starts at: I
expect to have to keep it in bench time, because command set A (9 s of bench time) must end before
54.5 % is reported and a sun at 5.3 to 6.7 s leaves too little charging time after it.

## R11 and R12, worst of 40 native seeds

- **R11: 53.5 %** (52.5 to 54.5; 53.8 % at 100:1). In percent of the battery one eclipse costs the
  same as before and the planner's rule is about the charge at the next eclipse, so the floor is
  nearly unchanged. What gets worse: bench-time latencies are worth 1.5 times more orbit.
- **R12: 58 % of the best** (50 to 70; 71.9 % at 100:1). The payload window of orbit 2 is shorter
  in bench seconds by 1.5, while the 2 s of latch-up off and the lag of the planner stay in bench
  seconds, so they are a larger share. I see a real risk that a seed falls below 50 %.

## Measured (added after the work; nothing above was edited)

Cluster run `cs05-l2-ref` at 403f8941 (k8s-worker1, 1 CPU, 2 Gi): level 2 reference at seeds 1 and
6, `no_crc` at seed 1, level 1 reference at seed 1. Run `cs05-l2-w2`: level 2 seed 1 on
k8s-worker2, the node of `cs04-l2-ref`.

| | predicted | measured |
|---|---|---|
| level 1, virtual s | 47 | 42.4 (seed 1; 41 to 43 by seed) |
| level 2, virtual s | 86 | 82.3 |
| level 1, Renode wall | 89 s | 57.3 s (worker1) |
| level 2, Renode wall, worker1 | 164 s | 105.7 and 106.1 s (seeds 1 and 6) |
| level 2, Renode wall, worker2 | 164 s | 162.0 s (seed 1) |
| level 2 with one computer build | 197 s | **195 s** on worker2 (162 + 33), 137 s on worker1 (106 + 31); cs04: 269 and 274 s on worker2 |
| R11, worst of 40 native seeds | 53.5 % (52.5 to 54.5) | **51.24 %, outside** (50.47 % over 600 seeds, 49.82 % at seed 660) |
| R12, worst of 40 native seeds | 58 % (50 to 70) | 58.2 % (53.3 % over 600 seeds) |

What the prediction missed:

- **R11.** The floor was said to be nearly unchanged. The first NOMINAL orbit charges for less
  time, eclipse 2 ends lower, and the planner switches the payload on at the start of the next sun
  with little margin. `budget.py` at 150:1: 50.9 % even with the payload never on.
- **Run length** is shorter than predicted (the level 1 end and the level 2 end were placed after
  the prediction, closer to their last events than the prediction assumed).
- **The end of the first eclipse** stayed in bench time, as expected.
- **Wall per virtual second** on worker2 is 1.97, as assumed (1.9). Worker1 is faster: 1.28.
