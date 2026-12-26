# Journal of Ana Georgescu

## Block 1 (~min 20)
Read the whole problem and all level-1 files in one pass. Ran the untouched starter: host suite 72/151, as expected.

Implemented R1 in gw_e2e.c (DLC -> CRC -> counter; drop counters; ref moves on jump, stays on repeat), R2/R3 in gw_cluster.c (rounding, signed PackPower /100000 halves away from zero, 30 ms timeout, two-good-frame recovery, BattLow only after a real 0x1A0), R4 in gw_doors.c, level-1 UDS in gw_uds.c (10 01/03, 22 F195, NRC 31), and on_body in main.c (only 0x310 and 0x7E0; 0x210 on change).

Hardware/API realism notes for the mentors:
- `vg_can.c: raw_filter_word(..., sub)` ignores `sub`; in both banks the second call writes the same ID as the first. I did not touch given bring-up code, but on real bxCAN this needs checking (16-bit scale vs 32-bit mask layout).
- The host API has no `has_1a0` field in `gw_cluster_t`; I kept a file-static flag reset in `gw_cluster_init`. Works for one gateway instance, but it is a smell in the struct design.
- `main.c` manipulates USART debug and CAN from callbacks with irq_lock; send_door_frame is called outside the lock in my on_body path to avoid nested irq_lock. Fine for Zephyr, worth having students notice.

Typed lines this block: about 120. Feeling: confident 4/5; curious whether the twin matches the host suite. Next block: run the twin and read host_tests.log.
BLOCK DONE

## Block 2 (~min 54, run 3)
Ran the twin: 148/151 host cases, only cluster-02, -05, -08 failing. Realised before any accepted 0x1A0 BattLow is 1 (soc_x2=0 < 20), not 0; dropped my extra has_1a0 gating and always fill SoC/BattLow/PackPower from cluster state. Reran: 151/151 host cases and all 12 shift checks pass, 23/23 points.

Everything passes. The twin matched the reference on timing (max 50.101 ms), door latency 66 us, and UDS response 306 us. My main realism concerns remain the `vg_can.c` filter-bank setup (unused `sub`) and the fact that `gw_cluster_t` has no has_1a0 flag if BattLow default were meant to be 0. Also worth noting: the spec phrase "before any accepted 0x1A0/0x130, those values are 0" is ambiguous for BattLow; students will likely read it as including BattLow and lose time on the host tests like I did. The 30 ms vs 30.001 ms boundary tests are good.

Feeling: satisfied 5/5. Done in 3 runs, 0 hints.
BLOCK DONE

