# HALO SCI link cost per block size (hc-01e)

All numbers from `./.lab run` on `renode-lab/base:zephyr4.4.1-renode1.16.1`, 4 CPU / 6 GiB,
`SCI_N=<n> VIRT_S=3 bash run_bc.sh` (the burst window starts at 2.0 virtual s). Peak MiB is the
maximum RSS of Renode alone from `/usr/bin/time -v`.

## Step 1: cost table (run `hc01e-table-2`)

| n | virtual s | wall s | wall s per virtual s | peak MiB | run id |
|---|---|---|---|---|---|
| 256 | 3 | 12.61 | 4.20 | 765 | hc01e-table-2 |
| 512 | 3 | 19.89 | 6.63 | 895 | hc01e-table-2 |
| 1024 | 3 | 46.20 | 15.40 | 1331 | hc01e-table-2 |
| 2048 | 3 | 147.27 | 49.09 | 2810 | hc01e-table-2 |

Every row ends with `ok=0: 1` (block 10); 256 and 512 finish all 58 SCI blocks by 3 s, 1024 57
and 2048 50.

## Step 2: where the memory goes (n=512, virtual s=3, run `hc01e-mem-2`)

- (a) Renode log level 3 (errors only), no `logFile`: `COST n=512 virt_s=3 wall_s=22.25 peak_mib=908`
- (b) only the BC evidence log file backend (no FC console): `COST n=512 virt_s=3 wall_s=21.38 peak_mib=895`
- (c) nothing else tried; both together: `COST n=512 virt_s=3 wall_s=22.54 peak_mib=900`

None of them stops the growth: peak RSS stays within noise (895-908 MiB) of the baseline 895 MiB
of n=512 in the table. The growth is in Renode itself (emulation state per interrupt), not in
its logging or the UART file backends.

RECOMMEND n=512

Extrapolated, not measured, from the 3 virtual s rows: at 2048 the peak already reaches 2810 MiB
and rises about 670 MiB per virtual s in the burst, so 10 s would far exceed 3 GiB (OOM) and
300 s wall (about 470 s). n=1024 would take about 154 s wall (fits 300 s) and peak about
1331 + 7 * ~340 = ~3.7 GiB (does not fit 3 GiB). n=512 takes about 66 s wall and peaks about
895 + 7 * ~140 = ~1.9 GiB, both inside the limits. n=512 is the largest n whose 10 s run is
extrapolated to fit 3 GiB and 300 s.