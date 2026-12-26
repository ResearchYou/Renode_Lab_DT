# cg02: predicted timing differences, twin against cluster (written 03:08, 26 Dec)

What was already seen when this was written: the constants of twin_cal.h were read from the cg01-l1-c
logs, and one run of check_smoke.py's diff for the smoke gateway had shown the pause values (twin 500,
cluster 400 to 500 us) and the close/reconnect "took" (199 twin, 200 cluster). No table of the four
quantities had been computed, no accepted/ gateway existed and no cluster run of this task had started.
So the smoke rows are partly informed; the accepted/ rows (check f) are a blind prediction.

Differences are |twin - cluster| per matched event, in microseconds.

| quantity | gateway | median | largest | why |
|---|---|---|---|---|
| (i) client TX to RX | smoke | under 100 | 600 | ticks and quanta are modelled; a CPU time that crosses a tick costs one tick (500) |
| (i) client TX to RX | poll_200 | 100 | 1000 | the same; poll and queue time-outs round to ticks; printk and CRC time are not modelled |
| (i) client TX to RX | threads_450 | 100 | 1000 | the same; the order of two threads that wake on one tick may differ: then a whole transaction (10 ms or more) for the second client |
| (ii) silence before a request | all | under 10 | 500 | both clocks count in 500 us ticks |
| (iii) pauses in cut replies at the gateway | all | 0 | 100 | the board moves bytes in 100 us quanta: 400 or 500 there, 500 in the twin |
| (iv) connect time | all | 0 | 200 | the first connect of a client has ARP on the board (400) and none in the twin (200); later ones 200 in both |

Expected: (i) within 2 ms, (ii) within 200 us except single ticks, (iii) within 200 us, (iv) 200 us on
each client's first connect only.
