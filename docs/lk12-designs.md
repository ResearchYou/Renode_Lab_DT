# MeterLink host suite: other correct designs (lk12)

The question asked of every host case group: which correct firmware would answer this
differently? The contract is the D1 table in both statements (and the head comment of the
two given `ml_frame.c`). A group is kept when the statement fixes its answer; a case that a
correct design can fail and no sentence covers is restricted or removed.

## D2 case groups

| Group (suite.py) | Inputs | What the statement says | A design that would differ |
|---|---|---|---|
| `fcs-worked-*` | `123456789`, `00` | D1 `ml_fcs(p, n)` is the check over n bytes; frame section fixes CRC-16/X-25 and `906E` for `123456789` | none |
| `fcs-random-*` | n 0..64 random bytes | D1: the check over n bytes; CRC-16/X-25 is fixed | none (a table-driven CRC gives the same values) |
| `build-worked-*` | six control frames, addr 0x21 | D1: writes the whole frame, both flags included, into out, returns its length; frame section fixes field order and stuffing | none |
| `build-random-*` | addr 0x10..0x70, any ctrl, 0..64 bytes with `7E`/`7D` | same; information length is 0..64 | none |
| `rx-reset` | zeroed `struct ml_rx` (given header: zeroed = empty) | header comment; frame section: flags open frames | none |
| `rx-worked-connect`..`information` | whole good frames, addresses incl. 0x21 and 0x00/0x21 | D1: true when the byte completes a good frame, whatever its address; frame section fixes bounds and stuffing | none; a receiver that rejects foreign addresses itself would differ, and D1 tells it to leave address to `ml_run` |
| `rx-worked-bitflip` | connect with one check bit flipped | frame section: wrong check is ignored | none |
| `rx-worked-prefix-then-frame` | 5-byte prefix then a whole refused frame | frame section: short/cut frame ignored, next flag opens another | none |
| `rx-worked-esc-tail` | frame ending in `7D` then a whole frame | frame section: a frame ending in `7D` is ignored; one flag ends a frame and starts the next | none; a receiver that requires a fresh flag after a bad frame would differ, and the frame section covers "one flag may end a frame and start the next" |
| `rx-random-mixed` | 3 noise bytes, whole frames with stuffed fields, extra flags | D1 + frame section (flags in a row are nothing; 4..68 bytes; 0..64 info) | none; a raw-byte receiver unstuffing at the closing flag answers the same |
| `may-worked-*` | `(1,6,4)`, `(2,6,4)` | D1 `ml_may_send`: true when fewer than window frames are unacknowledged; vs, va 0..7; `(vs-va) mod 8 <= window` | none |
| `may-*` (kept) | vs, va 0..7, window 1..7, `(vs-va) mod 8 <= window` | same | `outstanding != window` agrees when `outstanding <= window` (kept states) |
| `may-*` (removed) | `(vs-va) mod 8 > window` (168 cases) | D1 states fewer than window unacknowledged, but this state cannot exist with a legal sender | `outstanding != window` returns true for outstanding > window while `< window` returns false; D2 removes these states |
| `ack-worked-*` | `(7,6,2)`, `(2,6,2)`, `(3,6,2)` | D1 `ml_acked`: frames nr newly acknowledges, 0 when never sent; numbers 0..7 | none |
| `ack-*` | all 512 (nr, va, vs) in 0..7 | same | none; a loop from va looking for nr gives the same answer |

Case counts, before to after (D2): level 1 stays 340 (ml_fcs 22, ml_build 26, ml_rx_byte 282,
rx_reset 10); level 2 was 1305 and is 1137 (same codec counts, ml_may_send 450 to 282,
ml_acked 515). The 168 removed cases are the impossible `ml_may_send` states.

## D3 other correct codecs (`tests/data/codecs/`)

- `table_crc.c`: CRC through a 256-entry table built once.
- `residue_rx.c`: receiver runs the CRC over data and check bytes and expects residue `0xF0B8`.
- `raw_rx.c`: receiver keeps raw escaped bytes and unstuffs at the closing flag.
- `outstanding_ne.c`: `ml_may_send` written as `outstanding != window`.
- `ack_loop.c`: `ml_acked` walks from `va` looking for `nr`.
- `stuff_helper.c`: `ml_build` pushes every body byte through a stuffing helper.
- `info_on_success.c`: copies `out->info` only after the check passes.
- `info_early.c`: fills `out->addr`, `ctrl`, `info` before checking the CRC, returns false if bad.

## D4 and D5 notes

- `stored_frames` passed the level 2 model on all seeds 1 to 200 (0 failures) before its patch was
  written; `other_codec` is `table_crc.c` as the whole `src/ml_frame.c` (117 lines).
- `arm_acked_one` (returns 1 for any new number) failed `once` on the twin at seeds 1 and 2 and not in the
  model. Cause, read from the row flown again with its log (`lk12-review1`): the repeated request carries the
  receive number of its first sending, which is older than `va`. Without the range check `va` moves past
  `vs`, and 200 ms later the resend loop `for (k = va; k != vs; k++)` runs until the 8-bit counter comes
  round: some 250 old frames in a burst. The model counted without a limit and sent nothing. Its counter
  now wraps as the C's does; over seeds 1 to 20 no other variant of either level changed a byte of its log.
- With that correction the model says that `arm_acked_any` (no range check, the likelier mistake) fails
  `once` at 20 of 20 seeds, where it had failed nothing before, so it is a split mutant as well.
