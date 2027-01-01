# Journal of Ana Georgescu

## Block 1, entry 1 (~min 2)
Read problem.md once, plus renode/README.md and all of firmware/. Checks:
- Statement is self-contained (looks like a trimmed MS/TP). Codec is straightforward reflected CRC-8 0x81 / CRC-16 0x8408, inverted on the wire. Chose 40 ms inter-byte drop timeout (inside 20..90, keeps 12 ms gaps, drops 130 ms).
- Node: blocking tk_bus_get main loop; 4 worker threads for slow tk_point_read so bus handling is not blocked for 300 ms; postponed reply sent immediately; deferred value and queued report sent only on our token, at most one data frame then token to successor.
- Design decision: cache one outbox report locally (in case tk_outbox_get pops on call).
Realism notes for mentors (so far):
- 38400 baud would make a 21-byte frame ~5.5 ms on the wire; the twin sends in ~5 us, so R4 "one frame per turn" timing is not physically visible. Statement admits this.
- tk_point_read slow is 300 ms, matching the stated ~300.5 ms.
- tk_header_crc/tk_data_crc return pre-inversion values as specified.
Result: native codec check 18/18 PASS after fixing one bug (tk_frame_build forgot to invert the CRC-16; tests caught it immediately). First attempt at writing both files in one go hit the block typing allowance (299 > 160), so I reverted turnkeeper.c to the stub to stay under the allowance; codec is done.
Feeling: confidence 4/5, frustration 2/5. Codec clear; node needs a full write next block.
Next: write src/turnkeeper.c (main loop + 4 slow-read workers + report cache), then run-twin.
## Block 2, run 1 (~min 35)
Doing: wrote src/turnkeeper.c: blocking tk_bus_get loop, 4 worker threads for slow point reads, immediate poll reply and Reply Postponed, one data frame (ready slow answer first, else cached queued report) then token to successor.
Expect: codec + simulation all green, or if outbox_get does not pop I will see repeated reports in outbox check/log. Also watching whether tk_point_read fast blocks long enough to hurt token/poll timing.
Result: PASS on first twin run, all 16/16 checks, 38/38 points; idle 2% (limit 50%); 8 s simulated, bus run 9.9 s. Fast read did not threaten token/poll 15 ms limits; cached-report scheme worked with outbox_get.
Feeling: confidence 5/5, frustration 1/5. Clean, deterministic exercise once the frame format is read carefully.
Mentor notes / realism:
- The host codec test is well designed and caught the one real bug (inverted data CRC on build).
- Twin sends whole frames in ~5 us at 38400 baud; byte-time and turnaround ordering are invisible, as the statement admits. Students expecting 260 us per TX byte may be confused by the bus log showing all RX bytes at the same timestamp.
- Slow read is 300 ms with an immediate postponed reply, nice illustration of why you must not block the RX loop: a single-threaded node would miss tokens and polls.
- Main teaching points for students: reflected CRC convention (pre-inversion return values), length-based skipping of frames for others, a 20-90 ms inter-byte timeout, and at most one own data frame per token.
- tk_outbox_get semantics are slightly ambiguous from the header alone (pop or peek); caching one report locally makes both work, but this is worth stating for students.
BLOCK DONE