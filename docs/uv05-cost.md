# What a longer quantum breaks, and the cheapest setting that is still right (uv05)

## Cause

1. In a four-machine Renode 1.16.1 run, only the machine created last gets its timer interrupt at the right time.
2. The other three get it at the next quantum boundary, at most one per boundary.
3. With a 500 us tick and a 1 ms (5 ms) quantum their uptime runs at 1/2 (1/10) speed: 29.8 s (6.0 s) after 60 s.
4. So their heartbeat and 1 s lamps are written less often. UART frames are all received (80 of 80, 0 CRC errors, 0 overruns).
5. Why Renode does this is not known. It follows position, not identity (`uv05-diag`: `q1000rev` spares c0; `q1000idle`, with an idle fifth machine last, spares none).

`uv05-diag` (10 virtual s) also showed: without `SetGlobalSerialExecution` two same runs differ
(refused); without `SetGlobalAdvanceImmediately`, or with the settings made after the machines
(`uv05-pair90` `late1000`), the lamp counts stay those of Q1.

## Table (`uv05-table`, 60 virtual s, node k8s-worker2)

"Received" is good frames per controller of 80 sent; dropped, CRC errors and overruns were 0 in
every row. "Equal" is `cmp` of the five logs against B0; "shift" is the largest time difference of
one edge against B0 on c0..c3 (`trusted/tools/runtable.py`).

| Run | Build, quantum | Wall s | Peak KiB | Lamp lines c0..c3 | Received | Equal | Shift us |
|---|---|---:|---:|---|---|---|---|
| B0 | 2000 Hz, 100 us | 108.1 | 2196096 | 746 744 746 744 | 80 x4 | yes | 0 |
| Q04 | same, 400 us | 87.3 | 1960504 | 746 744 746 744 | 80 x4 | no | 300 300 300 0 |
| Q1 | same, 1 ms | 58.9 | 1562840 | 414 414 414 744 | 80 x4 | no | lines lost |
| Q5 | same, 5 ms | 36.9 | 1283216 | 150 150 150 744 | 80 x4 | no | lines lost |
| T1 | 1000 Hz, 100 us | 93.4 | 1988336 | 746 744 746 744 | 80 x4 | no | 300 all |
| T1q08 | 1000 Hz, 800 us | 70.5 | 1708084 | 746 744 746 744 | 80 x4 | no | 1000 1000 1000 300 (700 700 700 0 against T1) |
| TL | tickless, 100 us | 143.5 | 2669880 | 746 744 746 744 | 80 x4 | no | 800 800 800 36935 |
| TLq1 | tickless, 1 ms | 115.9 | 2325276 | 744 743 744 744 | 80 x4 | no | lines differ (against TL too) |
| L10 | loop 10 ms, 100 us | 65.8 | 1576348 | 746 744 746 744 | 80 x4 | **yes** | 0 |

T1, TL and L10 change the firmware, so their difference to B0 is not all the emulator's.
B0 is itself late on c0..c2: by at most 94 us against the spared machine (`uv05-diag`, c0 of
`q100` against c0 of `q100rev`); at 400 us that is 394 us. TL's 36.9 ms on c3 is tickless time
keeping (c3 has no quantum lateness). uv04's walls for B0 on k8s-worker1 were 144 and 170 s.

## Calibration (`uv05-table` `cal*`, one machine, 144 button edges)

| Loop iterations in the button interrupt | Edge to lamp, min / median / max |
|---:|---|
| 0 | 0 / 0 / 0 us |
| 1000 | 40 / 40 / 40 us |
| 10000 | 400 / 400 / 400 us |

The time grows with the loop, so neither log line carries a stale time; uv03's 0 us means "under
1 us". The loop costs 40 ns an iteration here, not the 60 ns of sk03's.

## The 90 s pairs (`uv05-pair90`, node k8s-worker1)

| Configuration | Walls s | Peak KiB | `cmp` of the pair | Frames |
|---|---|---|---|---|
| loop 10 ms, 100 us | 102.5, 103.2 | 2033832, 2030116 | 5/5 identical | 110 of 110 |
| loop 1 ms, 400 us | 141.4, 130.0 | 2608084, 2529060 | 5/5 identical | 110 of 110 |

The first 60 s of every log of the 10 ms pair are byte-equal to B0's. The 400 us pair differs from
it on c0..c2 by at most 300 us.

## What this means for the scenario

With build 25 s and host suite and validator 20 s, a 90 s evaluation takes about 148 s (loop
10 ms) or 186 s (400 us) of 300 s, and a run's peak is 1.9 or 2.5 GiB: a 3 GiB pod holds it
(largest pod peak seen here 2.7 GiB, under a 4 GiB limit). The loop period belongs to the
student, so the scenario cannot count on 10 ms. What it controls is the quantum: **400 us** keeps
every lamp line with a 2000 Hz tick and a lateness under 0.4 ms (8 % of R9's 5 ms); 100 us keeps
it under 0.1 ms but a 90 s run of B0 was not flown (from the 60 s walls, 162 to 255 s plus 45 s:
at or over 300 s on the slow node).

A student's firmware makes a long quantum wrong again with any timer period shorter than it: a
tick above 2500 Hz at 400 us (Zephyr's own default with tickless is 10000 Hz), a hardware timer
interrupt, or short tickless timeouts (inferred from the cause; not flown). The receive path does
not matter: the C# centre hands over a whole frame at one instant, at every quantum, and no byte
was lost, so the grader does not depend on it (real hardware spaces bytes 87 us apart; this model
does not test that). To notice the bad case the grader should void a run whose built `.config`
has a tick above the limit, and read SysTick's reload register (`0xE000E014`) of each controller
from the model during the run, since firmware can reprogram it. Neither check exists yet.
