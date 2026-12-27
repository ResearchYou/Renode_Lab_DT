# tm09: prediction of the rows on the images, committed before the first row

Images `renode-lab/tidemark` from the head this file is committed on (first the polling rows on
`tm09p-l1`/`-l2`, to set the processor budgets, then all rows on `tm09-l1`/`-l2`).

| Row | Level | Exit, verdict | Failed checks |
|---|---|---|---|
| reference@s1, s2, s3, s977, s4242, s1-again | 1 and 2 | 0 pass | none |
| starter@s1, s2, s3 | 1 and 2 | 1 fail | host-tests |
| silent@s1, starter_l1@s1, s2 | 1 | 1 fail | host-tests, reset-timing, identity, prom-crc, busy-read, raw-one-frame, line-period, line-values, protocol |
| silent@s1 | 2 | 1 fail | host-tests, reset-timing, identity, prom-crc, protocol, fifo-config, fifo-drain, fifo-samples, por-recovery, boot-retry |
| starter_l2@s1, s2 | 2 | 1 fail | host-tests, identity, prom-crc, fifo-config, fifo-drain, fifo-samples, por-recovery, boot-retry |
| polling@s1, s2 | 1 and 2 | 0 pass | none |

Polling driver, processor seconds (`renode_cpu_seconds_a` / `_b`): level 1 run A 10 to 40, run B 3 to
12; level 2 run A 30 to 120, run B 3 to 12 (run B ends early: after `FAULT PROM` the driver returns).
The verdict is pass at both levels, inside today's budgets (120 / 240 and 90 s).

Evidence of the reference at seed 1 against tm08's rows: `tm24-a.log`, `uart-a.log`, `tm24-b.log`
and `uart-b.log` byte for byte equal, 4 of 4 at each level (the images differ in text, weights and
one check of the grader, none of which reaches the emulation).  The seed 1 pair of this task: 4 of 4.
