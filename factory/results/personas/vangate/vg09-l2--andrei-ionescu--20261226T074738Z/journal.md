# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first, then skimmed problem.md. Level 1 routing files (gw_e2e.c, gw_cluster.c, gw_doors.c) look already filled in, so the real work is the level-2 TODOs: ISO-TP sending in gw_isotp.c, VIN and drop-counter DIDs in gw_uds.c, and the multi-frame loop in diag_thread in main.c. Never used Zephyr, but the CAN plumbing is already there.
Plan: write all three pieces in one go (FF + CF + FC parsing + STmin; VIN/D001; diag_thread wait-for-FC loop), then run once. I hate hint ladders, let's see how it builds.

## Block 1, run 1 (~min 20)
Doing: implemented ISO-TP TX (FF/CF, FC CTS/WAIT/OVFLW, block size, STmin), added VIN (22 F1 90) and drops (22 D0 01) responses, and the diag_thread loop that waits for FC and respects STmin. 109 typed lines this block.
Expect: build ok, host tests green for isotp_tx and uds; shift may still fail something (timing of CFs or P2 under load).
Feeling: confidence 4/5, curiosity 3/5. It looks straightforward, but Renode timing is the usual place these things bite.

Result: everything passed on the first run — build, 230/230 host tests, all 12 shift checks, 23/23 points. 0x7E8 had 40 frames, P2 max 340 us, no extra ids. Done in one block.
Feeling: confidence 5/5, satisfaction 5/5. Honestly the starter gave away level 1 and the Zephyr plumbing, so it was mostly ISO-TP segmentation. Not much Zephyr devicetree/Kconfig experience gained on a CV from this, but a clean win.
Next: done.

BLOCK DONE