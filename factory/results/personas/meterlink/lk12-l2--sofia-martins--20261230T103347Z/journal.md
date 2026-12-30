# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading `problem/problem.md` carefully. This is a protocol lab, "MeterLink, level 2". Only two files are mine: `firmware/src/ml_frame.c` and `firmware/src/meterlink.c`.

Abbreviations I do not know or that the statement does not define:
- "HDLC" (line 3): not expanded anywhere. I know it exists as a protocol name, but I will only use the rules written here.
- "CRC" is called "check (CRC)" and fully given by polynomial, start and XOR; also E1 gives a test value, so okay.
- "RNR"/"RR" are defined in the Terms table.
- "N(S)"/"N(R)" are defined as send/receive number.
- "FCS" appears in `ml_fcs` in the header, not expanded in the statement (I assume "frame check sequence", from the check description).

Math notes for the modulo 8 window:
- Let `vs`, `va` be in 0..7. Frames sent and not acknowledged count: `out = (vs - va) mod 8`.
- `ml_may_send(vs, va, window)` should be true iff `out < window`. Check test case `(1,6,4)`: `(1-6) mod 8 = 3 < 4` -> true. `(2,6,4)`: `4 < 4` -> false. Good.
- `ml_acked(nr, va, vs)`: frames outstanding are `va, va+1, ..., vs-1` (mod 8), total `out = (vs-va) mod 8`. If `nr` is the next expected number, the number newly acknowledged is `a = (nr-va) mod 8`, but only if `a <= out`; if `a > out`, `nr` was never sent -> 0.
  - Test `(7,6,2)`: out=4, a=1 -> 1. Good.
  - `(2,6,2)`: out=4, a=4 -> 4. Good.
  - `(3,6,2)`: out=4, a=5 > 4 -> 0. Good.

Plan for this block: implement these two functions, run `check` to see the host tests. Then next block tackle the long-answer splitting and window in `meterlink.c`.

## Block 1, before check (~min 10)
Doing: wrote `ml_may_send` as `((vs - va) & 7) < window` and `ml_acked` as `0` if `((nr - va) & 7) > ((vs - va) & 7)` else that difference (source: my equations above, problem.md table lines 36-37 and host test cases).
Expect: `ml_may_send_examples` and `ml_acked_examples` green; other level 1 tests already green from starter.
Feeling: confidence 4/5, frustration 1/5. The modulo arithmetic is clear.
Next: run `check`.

## Block 1, after check (~min 18)
Result: all 5 host cases pass (`ml_fcs`, `ml_build`, `ml_rx_byte`, `ml_may_send`, `ml_acked`). 8 typed lines this block.
Feeling: confidence 4/5, frustration 1/5. Good start, the modulo 8 formulas matched the expected values.
Next block: read the remaining `meterlink.c` TODOs and plan the send window, frame splitting, timers and idle end.
BLOCK DONE

## Block 2, design (~min 22)
Design notes before coding (all from `problem.md`, rules R2-R15):
- I keep `window` and `maxfield` from connect `info[0]`, `info[1]`. Split answer into chunks `min(maxfield, remaining)` and never more than 64 (ML_INFO_MAX).
- I keep `va` (oldest unacknowledged send number) next to `vs`. Outstanding is frames `va .. vs-1` mod 8. Store each sent frame's info in `sent[S]` (8 slots) so I can retransmit it with a fresh control byte (current `vr`).
- `pump()`: while connected, not reader-not-ready, more of `msg` left, and `ml_may_send(vs, va, window)`, send next chunk and advance `vs`/`msg_off`; set `last_tx`.
- `resend()`: send `sent[s]` for s from `va` until `vs`, in order, then set `last_tx`.
- `take_ack(nr)`: `a = ml_acked(nr, va, vs)`; if a>0 advance `va` by a; if frames remain, restart timer (`last_tx = now`).
- R13 timer: 200 ms = 200000 us, checked each loop. Restart on any send and when ack advances `va`; stop when `rnr`.
- R15 idle: `last_good` reset on every good frame for our address; if connected and `now - last_good >= 2000000` drop connection silently.
- R14 repeated frame: `ns != vr` gets `RR(vr)` only, no new read.
Plan: this block write state + `pump`, `resend`, `take_ack` + connect/disconnect resets; next block wire the frame handler and main loop timers.

Doing: added the new state fields and the three helper functions, reset state on connect/disconnect, reset `last_good` after address check.
Expect: firmware still compiles (helpers not yet all used); no twin run yet.
Feeling: confidence 3/5, frustration 1/5. The logic is clear but I must not type more than 60 lines in a block; I am at about 45.
Next: wire `handle_frame` and the loop timers in block 3. Note: `typing-left` says 56 lines, so this block costs 37.3 minutes — slower than I thought because the helper code was long. I must write less per block from now on. Block done, stopping even mid-task.
BLOCK DONE

## Block 3, before run 1 (~min 60)
Doing: wired the rest of `handle_frame`: `RR`/`RNR` call `take_ack`; `RNR` sets `rnr=true` to pause; `RR` clears `rnr`, resends from `va` at once if it was paused, then calls `pump()`; info frames call `take_ack` on their N(R); a repeated frame (`ns != vr`) only gets `RR(vr)`; finished answer sets `msg_off=0` and calls `pump()`. Loop now checks idle 2 s (`2000000u`), retransmit 200 ms (`200000u`), polls with `ml_byte_get(&b, 1000u)`. Source: problem.md rules R5-R15.
Expect: host tests still green; framing/connect/reads/split/ignores/once should stay green; long/frame-size/window/not-ready/retransmit/idle-end maybe green, but I expect some subtle bug in timers or repeated frames.
Feeling: confidence 3/5, frustration 2/5. 28 typed lines this block (within pace).
Next: run the twin once and read report.

## Block 3, after run 1 (~min 65)
Result: run 1 passed everything: 44/44 points, 18/18 checks, verdict pass. `long`, `frame-size`, `window-limit`, `window-used`, `not-ready`, `retransmit`, `once`, `idle-end` and `sequence` all green on the first twin run. The host suite reported 1362 of 1362 cases right.
Feeling: confidence 5/5, frustration 1/5. Very relieved that the modulo arithmetic and the timer design worked first time. I spent most of the time reading the statement literally before typing, which helped.
Feedback notes (for `feedback.json`): the problem statement is dense but the Terms table and worked examples E1-E6 are very helpful. "HDLC" is never expanded, and "FCS" is used in the header but not defined in the statement; I guessed from the check description. "RNR"/"RR" only appear in the Terms table, so I had to keep looking back. The rules R1-R15 are precise, and the sentence "use at least 16, or all that is left" together with "the 16 is not judged" was slightly confusing until I just used the announced maximum. The mention of "window `01..04`" in the control table and R10's 25 ms limit took me a second read.
Session ends: passed.
BLOCK DONE