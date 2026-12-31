# Journal of Ioana Popescu

## Block 1 (~min 0)
Read problem.md. It is a lot: hysteresis, latch, silence, buzzer pattern. I copied the level 1 flow and added arrays for active/latch, a 100 ms timer per condition using the clear thresholds, ack clearing latches, silence 2 s, and a buzzer toggle at half-period. I had to compress lines because typing-left said 76 > 50 (of, too much at once). Now 47 lines, costs 37.6 min. Did not run host tests first, but I did not touch mp_pure.c.
Expect: best case many checks pass; I am not sure about buzzer and silence edge timing.

Result: 36/36, all 17 checks passed on the first run! I was surprised, especially latch/silence/resound. Feeling: confidence 5/5, relief, still a bit unsure I could explain the buzzer pattern for the exam. Next: none, task done.
BLOCK DONE