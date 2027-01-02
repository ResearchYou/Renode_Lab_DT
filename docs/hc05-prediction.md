# hc05 prediction (written 2027-01-02 06:51, before the first pod)

Base: `~/lab-runs/hccost2` (lean level 1 draw 1: 112.7 s wall, 100.1 user + 12.5 sys as it is;
34.2 s with TIM4 at 10 kHz; 25.1 s with that and a 1 ms quantum, logs byte-equal) and step 1's
runs (`~/lab-runs/hc04`: policy reference 131..151 s, lean 95..99 s).

Processor seconds (user + sys) of one 30 virtual s run, level 1:

| firmware | today | A1 (TIM4 10 kHz) | A1 + A2 (1 ms quantum) |
|---|---:|---:|---:|
| policy reference | 135..160 | 60..80 | 45..70 |
| lean | 107..115 | 32..38 | 24..30 |

An evaluation (two runs of lean): about 65..75 s with A1, 50..60 s with A1+A2 (today 190).
With the policy reference: 120..160 s and 90..140 s. Level 2 runs cost about as much as level 1.

A2's logs: equal for `lean` (already seen on draw 1 level 1). For `policy` I expect equal too:
it acts on whole milliseconds, and the quantum only bounds when the timer of 100 ms is served.
One risk: at 1 ms quantum the hook's clock (SyncTime) is the same, so no line should move.

A4: one reset at 10 s changes the cost by under 2 %. A loop that resets for ever from 5 s on
still ends; every reboot costs the boot's instructions, not virtual time, so I expect 1..3
times the cost of lean (25..90 s) unless Renode's Reset of the whole machine is expensive.
