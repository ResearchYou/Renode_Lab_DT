# ud20 prediction (written before step E and before any emulator run)

What the reference with the jump check (`/* jump check: begin */` blocks of
`reference/firmware/src/health.c`: mean of the last 16 distinct values of
`baro_alt - z_est`, threshold 0.755 m) should do on the third flight (J drawn
1.25 to 1.75 m, sign drawn, time drawn 30.5 to 52 s on the 20 ms grid).

## Delay of the jump fault, 2,000 native evaluations from seed 9800000
From the ud18 delays of mean16 with distinct values (500 jumps per J):
J = 1.25: median 0.20 s, p99.9 0.29 s; J = 1.5: median 0.16 s, p99.9 0.24 s;
J = 1.75: median 0.14 s, p99.9 0.20 s.  Over J uniform in 1.25..1.75 m the
delay should have median about 0.16 to 0.18 s, 99.9 % about 0.26 to 0.30 s and
largest about 0.32 to 0.40 s, all below D = 0.50 s with no early fault (the
filter has taken the jump sample before the window can cross).
Place of the baro_alt/health_step call in hub.c: before `fusion_update_baro`
moves the estimate leaves the residual larger by the filter correction of the
new sample, so it should be 0.01 to 0.04 s faster (median about 0.15 s, largest
about 0.33 s) and have a larger delay margin than after it (median about 0.17 s,
largest about 0.39 s).  Expect before to win on the delay margin; if its margin
on another check is not smaller, it is the one kept.
Smallest margin over every check of the three flights: the jump delay worst
case against 0.5 s (about 20 to 30 %) or touchdown speed against 0.5 m/s
(about 25 %); expect the smallest to be within 0.12 to 0.18 of its limit.

## False alarms
The threshold is 8.9 sigma of the 16-sample mean (0.34 / 4 = 0.085 m), so in the
host suite's (b) 60 s healthy-with-noise and (c) 20 s four-repeat pattern cases
together the reference should have far fewer than 1 false alarm in 10,000
suite draws: count 0 in 100,000 draws (skipping repeated values is what keeps
(c) at 16 independent samples; without it, 4-sample repeats would be about
4.4 sigma and false-alarm at percent level).

## Processor time of flight 3 (Renode, labkit 1.9/1.10 pace marks)
The third flight is the same 60 s script and the same firmware work as the
other two, with 16 floats and a handful of comparisons each barometer sample.
Expect 33 to 38 s of processor time in Renode (the reference's two flights at
seeds 1 and 2 on k19-ud19 were 31.6 to 36.8 s), and about 30 to 40 s wall at
`AdvanceImmediately`; the three-flight level 2 evaluation about 165 to 180 s of
processor time, under the 300 s per-flight budget.
