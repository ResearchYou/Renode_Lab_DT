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

## Step 3: 10 s at n=512 (measured)

Run `hc01f-full-1`: `./.lab run` at 4 CPU / 6 GiB, timeout 1500, `VIRT_S=10 bash run_bc.sh` (no
`SCI_N`, so the default n=512). This run had the fake FC's block 10 fault switched off; the
fault is deliberate (the BC must report one block it cannot decode, `ok=0` with `err=-3`) and
is back in `trusted/fakefc/src/main.c`, so a default run shows `ok=0: 1` (block 10 only). The
fault changes one header field and none of the cost figures below.

- wall 75.97 s (renode rc=0), peak MiB 1710 (Renode alone, `/usr/bin/time -v`)
- `COST n=512 virt_s=10 wall_s=75.97 peak_mib=1710`
- blocks sent 258 (plan sci=258), SCI_OUT returned 257, `ok=0: 0` (fault off)
- sci-out latency: n=257 min=10012 median=10020 max=10028 us, so every one within 300 ms of its
  SCI; the one block without an SCI_OUT is the last plan block, sent too close to the 10 s end.
  The default `VIRT_S=10.05` is kept for that reason.

The measured 10 s n=512 run fits the limits with room: 1710 MiB (inside 3 GiB) and 76 s wall
(inside 300 s).

Extrapolated from the 3 virtual s rows (these two figures are projections, unlike the
measured n=512 run above): at 2048 the peak already reaches 2810 MiB and rises about 670 MiB
per virtual s in the burst, so 10 s would far exceed 3 GiB (OOM) and 300 s wall (about 470 s).
n=1024 would take about 154 s wall (fits 300 s) and peak about 1331 + 7 * ~340 = ~3.7 GiB
(does not fit 3 GiB). For n=512 the projection gave about 66 s wall and ~1.9 GiB; the run
above measured 75.97 s and 1710 MiB. n=512 is the largest n whose 10 s run fits 3 GiB and
300 s.