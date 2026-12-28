# Journal of Darius Stan

## Block 1, before run (~min 0)
Ok, first time with C firmware. Skimmed problem for examples: `22 F1 90` returns `62 F1 90` + VIN, `22 D0 01` returns 12 uint32 drop counters big-endian, long answers split FF/CF with `3S BS ST` flow control. Filled in the TODO parts in `gw_isotp.c` and the two `22` reads in `gw_uds.c` (compressed code so I don't type too many lines). Still need the long-answer loop in `main.c` before the twin will accept multi-frame replies, but let's submit and see the verdict.
Expect: host tests for ISO-TP and UDS reads go green; maybe long diagnostic answers still missing.
Feeling: tired, confidence 2/5, curiosity 4/5.

## Block 1, after run 1 (~min 38)
Result: 21/23 points, all host tests 230/230 green. Only `0x22 reads` red: VIN response not seen, because `main.c` still sends only one frame and never waits for flow control. Everything else from level 1 stayed green. Cool sim tho.
Feeling: confidence 4/5, less tired. Next: write the long-answer send loop in `main.c` with FC queue and STmin delay.

## Block 2, before run 2 (~min 38)
Doing: wrote the long-answer loop in `diag_thread` in `main.c`. Send FF/SF, if waiting for FC read `diag_fc_q`, handle WAIT/CTS/give-up from `vg_isotp_tx_fc`, delay each next frame by STmin from `vg_isotp_stmin_us`.
Expect: `0x22 reads` goes green, VIN/drop counters/pattern all sent.
Feeling: confidence 4/5.

## Block 2, after run 2 (~min 58)
Result: 23/23, all checks green. `0x22 reads` passed, VIN/drop counters/pattern all went through with FC and STmin. Done.
Feeling: confidence 5/5, tired but happy. Cool sim tho.
Next: done.

BLOCK DONE