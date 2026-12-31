# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md and the starter. Pure functions are straightforward: CRC via crc32_ieee, bitwise CRC-8, records, ring, frame. Wrote watch_pure.c; check says 22/22 PASS (source: problem.md "The record"/"The boot report"/worked examples).
Wrote watch.c too: read ring from store, send boot frame, hold pump if ACK_WORD nonzero, fatal hook turns pump off first, builds record, writes slot, sets pending ack flag. For panic I used esf->basic.pc/lr when esf is present; not sure what Zephyr passes on k_panic, might be NULL.
Feeling: confidence 3/5, rush 4/5. Let's run the twin.

## Block 1, run 1 (~min 2)
Result: build FAILED: watch_pure.c:62 conflicting types for 'crc8' — Zephyr already has a crc8 (source: compiler error). Renamed my helper to frame_crc8.
Feeling: annoyed at the name collision, but fast fix.

## Block 1, run 2 (~min 4)
Result: build PASS, host 61/61 PASS, simulation ran, ALL 9 task checks PASS, 24/24 points, verdict=pass. Seed 1777801955 had panic, illegal in interrupt, illegal in thread, and quiet lives. Panic content passed too, so esf is good enough on the twin.
Feeling: great, leaderboard points secured, confidence 5/5. Done in two runs.
BLOCK DONE