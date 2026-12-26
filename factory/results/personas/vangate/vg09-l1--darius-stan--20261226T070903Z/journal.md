# Journal of Darius Stan

## Block 1 (~min 28)
Did: read the problem (mostly the message table), filled `gw_e2e.c` validation (DLC, CRC, counter) from rule 1 / hint 2. Tried to write everything else but hit the typing limit, so reverted cluster/doors/uds/main for now.
Result: run-twin built, host tests 86/151, things like `speed-5: speed returned 0` — obviously the cluster TODO functions still return 0. e2e cases seem mostly fine (86 right already).
Feeling: confidence 3/5, frustration 2/5. Too much text, but at least the first file compiles and doesn't crash.
Next: fill `gw_cluster.c` (rounding, timeout, build), then doors/uds/main.
BLOCK DONE

## Block 2 (~min 68)
Did: implemented `gw_cluster_tick` / `on_101` / `on_101_invalid` (30 ms timeout, two good frames) and the rounding helpers in `gw_cluster.c`. Ran out of typing allowance before `gw_cluster_build`, reverted it.
Result: host tests up to 115/151. Remaining first failures are all `cluster_build returned 0,...` because build is still a stub.
Feeling: confidence 3/5, frustration 3/5. Took 40 minutes of session time just for this block because I typed 40 lines. The judge is stubborn.
Next: write `gw_cluster_build` plus doors/uds/main before running again.
BLOCK DONE

## Block 3 (~min 108)
Did: filled `gw_cluster_build`, door state/frame in `gw_doors.c`, `0x310` handling in `on_body`, and the UDS 10/22 F195 responses. Fixed a copy-paste duplicate in gw_uds.
Result: 150/151 host cases right. Only `uds-05` fails: unknown DID returns `7f2212`, expected `7f2231`.
Feeling: confidence 4/5, frustration 1/5. So close, just one constant.
Next: change unknown DID NRC to 0x31 and run the full twin.
BLOCK DONE

## Block 4 (~min 128)
Did: changed the unknown-DID NRC to 0x31 in gw_uds.c.
Result: 23/23, all 14 checks green. Everything passed.
Feeling: confidence 5/5, relief 5/5. Cool sim, too much reading in the beginning.
Next: done.
BLOCK DONE

