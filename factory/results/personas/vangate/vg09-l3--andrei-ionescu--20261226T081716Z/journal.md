# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Skimmed the firmware first: levels 1-2 are already filled in (e2e, cluster, doors, isotp, main). Only three TODO(level 3) remain in gw_uds.c: S3 timeout/lockout in gw_uds_tick, SecurityAccess 0x27, WriteDataByIdentifier 0x2E D010.
Read the level 3 part of problem.md. Feels like normal UDS bootloader stuff, I've done the session/security state machine on STM32 before though not ISO-TP.
Wrote the whole thing in one go: xorshift32 seed, key via gw_seedkey_compute, attempts counter, 2 s lockout, S3 >5 s back to default, 2E with the exact NRC check order from the spec.
Expect: native tests mostly green, maybe an edge case in check ordering.

## Block 1, before run 1 (~min 10)
Doing: implemented all level 3 TODOs in gw_uds.c.
Expect: shift runs; am mainly unsure about lockout vs wrong-length precedence and whether S3 expiry should clear attempts.
Feeling: confidence 4/5, not stressed.

## Block 1, after run 1 (~min 31)
Result: 253/253 host cases right, 15/15 checks, 26/26 points, shift seed 3966913982. All green on the first run.
Feeling: confidence 5/5, smug. First try, no hints. Only complaint: nothing in this lab told me what Zephyr devicetree/Kconfig looks like since I never had to touch it, so the "learn Zephyr" goal was mostly reading someone else's main.c. The UDS state machine is the same as any bootloader. Charged 30.9 min for 108 typed lines though, the pace meter is harsh for people who write the whole file in one go like I do in Keil.
Next: done, going to show the results to my team lead.
BLOCK DONE

