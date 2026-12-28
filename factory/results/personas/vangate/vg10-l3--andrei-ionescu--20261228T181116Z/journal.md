# Journal of Andrei Ionescu

## Block 1 (~min 8)
Did: read the starter (main.c, gw_uds.c, gw_isotp.c, headers) first, then skimmed problem.md level 3. Wrote all of level 3 in gw_uds.c in one go: gw_uds_tick (lockout expiry + S3 5 s), 0x27 01/02 with xorshift32 seed, seedkey_compute, NRC order, 3-attempt lockout, and 2E D010 with the required check order (13, 7F, 33, 31, 13).
Expect: build + host tests green on first shot, shift maybe some UDS security edge case.
Feeling: confidence 4/5, impatient. Zephyr/Kconfig/devicetree is new to me but none of it needs touching here; main.c and ISO-TP were already done. Looks like CAN/UDS logic from work.
Next: run the twin.

## Block 1, run 1 (~min 29)
Result: all 15 checks / 26 points green on the first run, host 253/253, shift seed 2521936738. No hints used, one run used. UDS security test exercised seed/key, wrong keys, lockout and unlocked 2E D010 as I read them.
Feeling: confidence 5/5, satisfied. Honestly the task is almost all given; the level 3 part is standard UDS logic and the problem statement spells out every NRC order, so no Zephyr learnings beyond seeing CONFIG_/devicetree in main.c and app.overlay. Toolchain note: the Renode run took a couple of minutes and the run-twin wrapper hides the progress bar, but the report answers everything clearly.
Done: level 3 complete, pass.
BLOCK DONE

