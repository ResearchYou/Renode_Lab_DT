# bn07a: TurnKeeper level 1 — why all six personas passed at the first judged run

Worktree: ~/lab-wt/turnkeeper-scn at 00758650. Reading-only study.

## Q1 What the student has to write

Reference is four functions in `reference/firmware-l1/src/tk_frame.c` (114 lines) and eight helpers plus `tk_run` in `reference/firmware-l1/src/turnkeeper.c` (89 lines); the starter is 42 + 12 = 54 lines of stubs.

Whole-file diff counts (commands written beside them; both exit 1 because the files differ, expected):
- `git diff --no-index --stat firmware/src/tk_frame.c reference/firmware-l1/src/tk_frame.c` -> `{firmware => reference/firmware-l1}/src/tk_frame.c | 118 +++++++++++++++++----` / `1 file changed, 95 insertions(+), 23 deletions(-)`
- `git diff --no-index --stat firmware/src/turnkeeper.c reference/firmware-l1/src/turnkeeper.c` -> `1 file changed, 83 insertions(+), 6 deletions(-)`

`tk_frame.c`, function by function (counts from `sed -n '<a>,<b>p' reference/firmware-l1/src/tk_frame.c | wc -l`):
- `crc(value, poly, p, n)`, added helper lines 13-22, 10 lines (`sed -n '13,22p' ... | wc -l`). Statement tells WHAT with the parameters: line 36 "Header check: CRC-8, reflected polynomial `0x81`, start `0xFF`, over type to length, sent inverted." and line 37 "Data check: CRC-16, reflected `0x8408`, start `0xFFFF`, over the data, sent inverted, low byte first."; line 43 "`tk_header_crc` and `tk_data_crc` return the check value **before** the inversion." The shift/xor bit loop itself is not written in the statement; hint 2 (docs/hints-l1.md:8-10) spells it out: "take the lowest bit, shift right, and when the bit that fell out was 1, combine with the polynomial."
- `tk_header_crc`, lines 24-27, 4 lines (`sed -n '24,27p' ... | wc -l`); the diff replaces 3 stub lines with 1 (`-U0` hunk `-12,3 +26 [1]`). Statement line 36 + line 43 + table line 47 `00 05 03 00 00 -> fa; 01 03 08 00 00 -> 28; 05 03 08 00 03 -> 37`. Tells WHAT and pins it with three examples; not the loop body.
- `tk_data_crc`, lines 29-32, 4 lines (`sed -n '29,32p' ... | wc -l`); diff replaces 3 stub lines with 1. Statement line 37 + line 43 + table line 48 `01 12 07 -> 8e 4e; 81 12 07 0b ea -> 48 94; 10 2a 01 -> 93 8c`. Same.
- `tk_frame_build`, lines 34-53, 20 lines (`sed -n '34,53p' ... | wc -l`); diff hunk `-26,7 +36,17` = 17 added lines. Statement line 33-34 gives the byte layout "`55 FF`, type, destination, source, length high, length low, header check; if the length is not 0: the data, data check low byte, data check high byte."; line 43 inversion; table line 49 gives three complete worked frames (`token 3->5 55 ff 00 05 03 00 00 fa`; poll; request). WHAT with byte-exact examples; helper decomposition is left to the student.
- `tk_rx_byte`, lines 55-114, 60 lines (`sed -n '55,114p' ... | wc -l`); diff hunk `-37,5 +57,57` = 57 added lines. Statement gives WHAT and every edge case: line 52 "`tk_rx_byte` takes one byte and its time and returns true when `out` holds a whole, correct frame."; line 40-41 "Frames for others are up to 501 bytes long and you must count through them."; line 50 example "that request byte by byte -> type 5, destination 3, source 8, data `01 12 07`; its last byte changed -> nothing; 130 ms of silence after byte 5 -> nothing"; line 71 R8 "a frame with a wrong header or data check, a frame for another station, a broadcast request and anything inside another frame's data draw nothing"; line 72 R9 "dropped after 60 ms without a byte ... gaps of 2 to 12 ms inside a frame are kept, 130 to 200 ms are dropped". The state-machine structure (fields `have`, `skip`, `last_us`, preamble re-hunt, skip count `len+2`) is not in the statement; hints 3-5 (docs/hints-l1.md:13-24) tell it: "hunt for `55` then `FF` ... collect the header, check it, and only then believe the length", "count through all of its data and both check bytes".

`turnkeeper.c`, function by function (ranges from `grep -n` and `sed -n '<a>,<b>p' reference/firmware-l1/src/turnkeeper.c | wc -l`; the single diff hunk `-8,0 +6,69` adds all helpers):
- globals `self`, `successor`, lines 6-7, 2 lines. Statement line 25 "`tk_address` and `tk_successor` tell who you are and whom you pass the token to". WHAT.
- `send`, lines 9-14, 6 lines. Statement line 64 R1 "Frames you send are well formed, with your address as source"; line 24 `tk_bus_send` sends. WHAT (helper not asked for).
- `send_data`, lines 16-19, 4 lines. Statement line 58 "A report from the queue is a type 6 frame to the address the queue gives, with the data as given." WHAT.
- `value_of`, lines 21-28, 8 lines. Statement line 56-57 "Your answer is a type 6 frame to the requester with the data `81 point tag value_hi value_lo`, the value read for this request."; line 69 R6 "with a value read after the request, within 250 ms". WHAT with exact bytes.
- `send_queued`, lines 30-38, 9 lines. Statement line 67 R4 "At most one queued data frame per token"; line 70 R7 "A queued report is sent once, with a token". WHAT; the order relative to the token is only implied (see Q3, Sofia).
- `use_token`, lines 40-44, 5 lines. Statement line 66 R3 "then the token goes on to your successor"; no statement sentence says "send the report before the token"; hint 8 (docs/hints-l1.md:37-38) says "ask the queue once, send that report if there is one, then pass the token. The pass comes last".
- `request`, lines 46-55, 10 lines. Statement line 56 "A request is a type 5 frame with the data `01 point tag`."; line 69 R6; table line 49 request example. The reference adds validation `if (f->len != 3 || f->data[0] != TK_OP_READ) return;`; statement does not state that check in the requirement table, hint 9 (docs/hints-l1.md:41) does: "Check the request's length and operation". WHAT mostly; one validation detail only in hint/implied by frame definition.
- `handle`, lines 57-73, 17 lines. Statement line 65 R2 "You send only while you hold the token, or in answer to a poll or request for you"; line 66-69 R3/R5/R6; line 71 R8 "a frame for another station, a broadcast request ... draw nothing". WHAT; the broadcast destination value is never named (addresses 0..15, R8 mentions broadcast; a student relies on `dst != self`).
- `tk_run`, lines 75-89, 15 lines. Statement line 24 "`tk_bus_get` gives you each received byte with the time the interrupt took it"; line 73 R17; line 127-128 "Wait in a blocking call or a sleep: `tk_bus_get` with `K_NO_WAIT` is allowed only in a thread that also sleeps."; hint 6 spells the loop. Here the statement tells HOW to wait (blocking call/sleep), and `bash tests/run.sh` is named at line 29.

In short: the statement holds every wire format, CRC width/polynomial/start/inversion, exact application payload, every limit, worked examples for every pure function, and the list of events in the run (lines 77-83). Almost everything the reference adds is stated as WHAT and pinned by byte examples; only the receiver state machine and helper decomposition are left to the student, and hints 2-10 give those too.

## Q2 The 14 checks of level 1

not answered: in progress

## Q3 The six sessions

not answered: in progress

## Q4 Feedback

not answered: in progress

## Q5 Comparison

not answered: in progress

## Q6 The host tests the student gets

not answered: in progress

## Q7 Options

not answered: in progress