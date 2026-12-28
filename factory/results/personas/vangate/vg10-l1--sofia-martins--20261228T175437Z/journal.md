# Journal of Sofia Martins

## Block 1 (~min 0-10)
Read problem.md carefully. Terms I had to look up in the table: DLC, E2E, CRC, ISO-TP, UDS, NRC, DID, P2, S3, STmin, BS, PCI, SF/FF/CF/FC, VIN, alive counter, xorshift32, Motorola/Intel bit numbering. The table helps, but several abbreviations are only in the table and not spelled out when first used (e.g. `S3`, `STmin`); I noted them.

Rule 1 equations before coding:
- Accept only if DLC = 8, CRC valid, and counter step d in {1,2}.
- d = (counter - ref) mod 16.
- d=0 (repeat): drop counter, ref unchanged.
- d>2 (jump): drop counter, ref := received counter.
- First good frame after init or 0x101 timeout: accept, ref := counter.

I start with gw_e2e.c because problem.md says "Start with gw_e2e.c, then gw_cluster.c" and native-tests covers it. Editing gw_e2e.c: add includes vg_codec.h and vangate_dbc.h; implement gw_e2e_validate. Expect native E2E cases green, cluster/doors/UDS cases still red.

Feeling: confidence 3/5 (clear rule, but C bit masks are not my strength), frustration 1/5.

## Block 1, after run 1 (~min 8)
Result: all 48 e2e host cases PASS (PASS e2e-0-01..24, e2e-1-01..24). Remaining host failures: speed-*, soc-*, batt-low-*, power-*, cluster-*, doors-*, uds-03/04/05. Build and trusted-inputs green. Twin checks not run yet because host suite fails.
Noted from host_tests.log: speed cases show clipping at 4095 in expected values, and cluster cases check timeout at 30.000 ms vs 30.001 ms, so the boundary "older than 30 ms" should be `> 30000`, not `>=`.
Feeling: confidence 4/5, frustration 1/5. Next block: gw_cluster.c conversions and timeout.

## Block 2, before run 2 (~min 30)
Implemented gw_cluster.c:
- timeout: `!has_101 || now - last > 30000` (strict >, since 30.000 ms is not timed out and 30.001 ms is).
- on_101: if gap > 30 ms, clear pending count and SpeedValid; count consecutive good frames to 2 for recovery.
- Speed conversion: `(speed_x100 + 5) / 10`, clip 4095. SoC: `(soc_x2 + 1) / 2`, clip 127. BattLow: `soc_x2 < 20`. Power: product / 100000 with half-away-from-zero, clip -127..127.
Expect all cluster/speed/soc/power host cases green; doors and UDS still red.

## Block 2, after run 2 (~min 38)
Result: 125 of 151 host cases right; all cluster, speed, soc, batt-low, power cases now PASS. Remaining failures only doors-* and uds-03/04/05.
Typing this block: 50 lines -> charged 33.3 min of session time (I did not realize going over 30 lines is charged proportionally; noted).
Feeling: confidence 4/5, frustration 2/5 about the 33-minute cost for one block.
Next block: gw_doors.c (counter, pack 0x210) and gw_uds.c diagnostics.

## Block 3, before run 3 (~min 60)
Implemented gw_doors.c: mask doors to 4 bits, return true only when changed; next_frame increments counter mod 16 before packing with vg_pack_210.
Implemented gw_uds.c: 10 echoes the requested session and stores it; 22 F195 returns 62 F1 95 "VG03" (7 bytes); unknown DID returns NRC 0x31.
Implemented on_body in main.c: handle 0x7E0 as before, handle only 0x310 (DLC 8) -> vg_unpack_310 -> gw_doors_set -> send_door_frame(0) on change; all other body ids ignored.
Expect all 151 host cases green and the shift to run.

## Block 3, after run 3 (~min 62)
Result: 151/151 host cases PASS, and all 14 checks PASS, score 23/23, verdict pass! The run took only 2-3 min of the block.
Noted for feedback: the problem statement is dense with undefined abbreviations that are only explained in the glossary table; and C bit/pointer plumbing is where I needed to be most careful. The host test log helped identify the exact 30 ms boundary.
Feeling: confidence 5/5, frustration 1/5 (but the 33-minute charge in block 2 surprised me; the cost of going over 30 lines should be stated more clearly at block start).

BLOCK DONE

