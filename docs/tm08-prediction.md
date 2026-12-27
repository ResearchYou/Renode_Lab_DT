# tm08: prediction of the first rows on the image

Written before any run of the image `renode-lab/tidemark:tm08-l1` / `-l2`. Rows: `trusted/tools/pack.py`.

| Level | Rows | Exit | Verdict | Failed checks |
|---:|---|---:|---|---|
| 1 | `reference@` s1, s2, s3, s977, s4242, s1-again | 0 | pass | none |
| 1 | `starter@` s1, s2, s3 | 1 | fail | `host-tests` (run checks not run) |
| 1 | `silent@s1` (run anyway) | 1 | fail | `host-tests`, `reset-timing`, `identity`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values`, `protocol` |
| 1 | `no_id_check@` s1, s2 | 1 | fail | `identity`, `prom-crc` |
| 1 | `reset_nowait@` s1, s2 | 1 | fail | `reset-timing`, `identity`, `prom-crc`, `busy-read`, `raw-one-frame`, `line-period`, `line-values` |
| 1 | `two_frames@` s1, s2 | 1 | fail | `raw-one-frame`, `line-values` |
| 2 | `reference@` s1, s2, s3, s977, s4242, s1-again | 0 | pass | none |
| 2 | `starter@` s1, s2, s3 | 1 | fail | `host-tests` (run checks not run) |
| 2 | `silent@s1` (run anyway) | 1 | fail | `host-tests`, `reset-timing`, `identity`, `prom-crc`, `protocol`, `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry` (`fifo-overrun` passes: nothing to overrun) |
| 2 | `no_retry@` s1, s2 | 1 | fail | `boot-retry`, `identity`, `prom-crc`, `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery` |
| 2 | `fifo_per_sample@` s1, s2 | 1 | fail | `fifo-drain` |
| 2 | `drain_delayed_6ms@` s1, s2 | 1 | fail | `fifo-drain`, `fifo-samples` |

Measured starter baseline, so: `build` only at both levels.

Wall time of one evaluation at `--cpu 1` (tm06 parts: build 28 s, run A 14 s / 32 s, run B 9 s):
level 1 reference 50 to 90 s, level 2 reference 70 to 120 s; the starter 30 to 50 s.

Numbers of `tm07-all`'s reference expected again to the microsecond (same `tm24.c` and given
files; only the build directory differs): level 1 seed 1 reset gap 4399 us (CS rise 104 us),
trigger-to-read 5995 us, trigger period deviation 6 us, line T error 96 us; level 2 seed 1 reset
gap 4403 us, drain 24 us, FIFO T error 802 us, POR notice 522 us and resume 7321 us, first data
36805 us after the window; frame and line counts (100 lines; 747 drains, 2988 lines).
