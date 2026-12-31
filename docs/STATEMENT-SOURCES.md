# Statement sources (cl08)

`SPEC` is `~/Renode_Lab_DT-factory/factory/plans/cargolog/SPEC.md`; `cargo.py` is `trusted/model/cargo.py`; `suite.py` is
`trusted/native/suite.py`; `Bench` is `trusted/renode/CargoBench.cs`; `grade.py`, `checks.py` are under `trusted/tools/`;
`cl.h`, `cl_pure.h` under `firmware/include/`; `TRUSTED`, `MEASUREMENTS`, `DELTA-clNN` are files of this directory. Quoted log
lines are from run `cl06-pod5`, seed 1 (`ref1`, `ref2`), copied to `tests/data/statement/`. "Both" rows hold in both statements,
"1" and "2" in one. `tests/test_statement.py` recomputes the numbers and examples.

## Story, files, interface, terms

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|statement is the standard; unit, chip, rules, numbers are the lab's|SPEC:13|same|
|both|story: recorder, SPI flash, crane, bad places, flips, depot|SPEC:15-18|same; level 1 omits "grows new ones" (SPEC:29: in-use failures are level 2)|
|both|four files are yours, rest given; grader builds given plus four; other files are not built|SPEC:316-318; grade.py:74; TRUSTED (Grader)|same|
|both|`cl_pure.c` also compiled on the host without Zephyr|grade.py:207-210|same; "only cl.h, cl_pure.h and standard headers" is advice from it|
|1|starter has SPI set-up, id, page read; `cl_start` never returns|firmware/src/cl_flash.c:9-70; cl_ftl.c|same|
|2|starter is the level 1 solution with TODO(level 2); fails only `answers`, `double`; 28 of 33|DELTA-cl06 (Starters); MEASUREMENTS:23,60|same|
|both|main.c: init, cl_start, ready, one request at a time; main thread, 4096-byte stack|main.c:12-26; prj.conf:8|same|
|both|prototypes; which wait; answer takes data only with `CL_DATA_OK`|cl.h:17-32; cl_pure.h:13-17; cl_bench.c (cl_bench_wait, cl_bench_answer)|same|
|both|meaning of DONE, DATA_OK, EMPTY, FULL; 96 pages: full never right|SPEC:109-111,136; cargo.py:929-950|same|
|1|`CL_DAMAGED` never right at level 1|cargo.py:941-956; SPEC:84|derived: no double flips at level 1|
|2|`CL_DAMAGED`: two changed bits|SPEC:145; cargo.py:942-944|same|
|both|the terms (one sentence each)|SPEC:60-98,149-157; cargo.py:19-25|definitions, worded from these|
## The chip

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|16 sectors, 16 pages, 256 bytes, 64 KiB|SPEC:60-61; cl.h:8-10|same|
|both|spi1, node cn128, mode 0, CS PA4, 3-byte address page x 256|SPEC:61; cl_flash.c:9-14,50-56; overlay; renode/README.md|same; "most significant first" from cl_flash.c:52-55|
|both|frame = CS low to high; command table 9F, 05, 06, 03, 02, 20 and lengths|SPEC:63-70; Bench:986-1114; TRUSTED:37-39|added: exact lengths, page boundary, wrap|
|both|busy 400 us / 3 ms; 5 ms / 400 ms|SPEC:69-70; Bench:35; cargo.py:34-35|same|
|both|status bits 0,1,2; fail shows until next operation; write enabled cleared at the end|SPEC:66-67; Bench:176,213,279-280,1045|added: how long fail shows (Bench)|
|both|array changes at end of busy; busy: only 05, read gives FF; ignored commands, chip.log only|TRUSTED:34-40; DELTA-cl02 s.3; Bench:1031-1039|same|
|both|marked = byte 255 of page 0 not FF; mark program; factory-bad not programmed or erased; erase loses mark; program leaves junk, no fail|SPEC:72-77; Bench:173,180-182; TRUSTED (Chip)|same|
|2|sector gone bad: every later program and erase fails; first failed program junk, later nothing; failed erase leaves content; pages readable; mark on failed and written page|SPEC:74-77; Bench:184-194,221-231,281-304; cargo.py:345-355,398-407|same|
|1|mark is the one program on a non-blank page; no sector goes bad|SPEC:76-77; cargo.py:240-258 (level 1 plan has no failure)|same|
## Cuts, flips and the run

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|only the chip survives; processor flash rewritten, RAM overwritten, RTC registers cleared; a board would keep them|SPEC:112-113,423; TRUSTED (A cut)|same|
|both|program cut: first n bytes, n 0..256, nothing else|SPEC:79-80|same|
|2|erase cut: no page blank or decodable, byte 255 of page 0 as it was|SPEC:80-81; Bench:328-336|same|
|both|cuts between requests right after an answer; also in cl_start|SPEC:119,127; Bench:454-468,356-379|derived: cuts are counted on commands|
|1|level 1 cuts no erase|cargo.py:223|same|
|both|0 bytes: blank; 4..200: not decodable, `CL_BAD`; 202..249: the depot's rule decides, `cl_check` the same; 1..3 and 201: nothing promised|SPEC:81-82,356; suite.py `LATE`; SPEC-DELTA-cl08|changed by cl08|
|both|250 bytes or more: whole page|cargo.py:111|derived: bytes 250..255 are FF|
|both|write cut before answer reads old or new; first read fixes|SPEC:139,183; cargo.py:945-951|same|
|both|own reset: chip keeps supply, request unanswered|SPEC:114-115; Bench:102-136|same|
|both|flips only bytes 0..249 of completely programmed pages; 1 (L1) or 2 (L2) bits|SPEC:83-84|same|
|both|flips hit every copy with the highest sequence number; stay on the chip|cargo.py:413-441; Bench:582-642|not in SPEC; the model does it|
|2|two flips: no cut, no failure until the next completed write|SPEC:84-85; cargo.py:284-290; Bench:237-240,448|same|
|2|40 programs after a program or erase cut, or a failure, before the next such one|SPEC:85; cargo.py:45,286-290,784-786|DIFFERENCE: a cut between requests does not start the spacing|
|1|124 writes, 872 requests, 2 factory-bad (one in 0..3), 36 never written, 6 flips, 5 program cuts, 1 between|SPEC:167-178; cargo.py:180-223|same|
|2|802 writes on 256 pages, 1 factory-bad, 2 gone bad, program/erase/idle cuts, 6 single flips (2 with a cut), 4 double, each read then written; all 96 read after cuts and at end|SPEC:168-178; cargo.py:225-258|same|
## Page format, code word, examples

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|one copy per physical page; little endian; fields 0..1, 2..5, 6..197, 198..201, 202..247, 248..249, 250..255|SPEC:88-98; cargo.py:107-111|same|
|both|CRC-32 IEEE reflected, EDB88320, start FFFFFFFF, inverted; check value CBF43926|SPEC:95,345-346; Bench:796-813|same|
|both|mark not covered by CRC or code word|SPEC:95-98,356|same|
|both|depot: code word first (two flips or an unknown position: does not decode), one bit corrected, CRC, number < 96; bytes 202..255 and bits 12..15 not looked at|cargo.py:88-133; SPEC:105-107; DELTA-cl04|added: what is not looked at|
|both|highest sequence number, marked sectors included; plain unsigned; equal numbers not promised|SPEC:105-107; cargo.py:136-143|added: unsigned and ties (model)|
|both|reads after a cut must agree with the depot|cargo.py:1012-1017|derived from the image check|
|both|protected bits, positions 3,5,6,7,9.., last 1995; check bits; bit 11; bits 12..15; byte order|SPEC:100-103; cargo.py:58-85|same|
|both|corrects one, detects two|SPEC:23; cargo.py:88-104|same; corners in the pure table|
|both|E1 six words, E2 positions, E3 bytes, E4, E5|SPEC:344-345; cargo.py:58-136; computed by test T3|same|
## Pure functions

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|235 cases drawn anew; judge only these facts; "place"|TRUSTED:108; SPEC:348-349; suite.py|same|
|both|cl_code, cl_correct, cl_pack, cl_check, cl_newer: judged and "not judged"|SPEC:351-360; suite.py:72-300|same words for "not judged"|
|both|enum values of cl_fix and cl_kind|cl_pure.h:10-11; SPEC:354-356|same|
## Rules and limits

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|R1 writes answered done; full never right|SPEC:136; cargo.py:929-932|same|
|both|R2 chip holds the page when done|SPEC:137; cargo.py:933-934; Bench:440-445|same|
|both|R3 last acknowledged write or empty|SPEC:138; cargo.py:952-957|same|
|both|R4 old or new, and stays so|SPEC:139; cargo.py:945-951|same|
|both|R5 one flip put right|SPEC:140; cargo.py:953-959|same|
|both|R6 no program of a non-blank page|SPEC:141; cargo.py:970-981|same|
|both|R7 marked sector untouched|SPEC:142; cargo.py:975-977|same|
|both|R8 depot reads acknowledged writes at END|SPEC:143; cargo.py:1012-1017|same|
|both|R9 host suite|SPEC:144; grade.py:207-215|same|
|2|R10 damaged or right data until the next done write|SPEC:145; cargo.py:935-944|same|
|2|R11 marked before next answer, not used; cut excuses|SPEC:146; cargo.py:925-926,960-962,978-991|same|
|2|R12 400 ms REQ to ANS|SPEC:147; cargo.py:43,927|same|
|2|R13 250 erase commands|SPEC:148; cargo.py:44,1018|same|
|both|dropped after 500 ms / 2 s; three in a row; GIVEUP fails all run checks but run-completes|SPEC:128; Bench:39,41,524; cargo.py:1006-1010|same|
|both|virtual limit 20 s / 60 s|SPEC:128; Bench:40,669|same|
|both|declare ready within 1 s or requests come|Bench:36; TRUSTED:59|same|
|both|budget 70 / 230 s; half of plan: fail, else void; wall 210 / 690 s void|grade.py:59-60; completion.py:238; MEASUREMENTS|same|
|both|sleep while busy; 500 us tick|prj.conf:10-11|advice; MEASUREMENTS:44-51 shows polling designs still pass|
|2|cut in collection uses a sector: one spare too few; half-filled sector is room; equal copies|SPEC:155-157|same|
|1|room is enough without erasing; nothing has to be erased|SPEC:29,438-441; DELTA-cl06|same|
|both|free choices|SPEC:150-153|same; level 1 words "collected" as "emptied"|
## Checks, running, log, hints

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|check ids, points, order; 24 / 33|checks.py:17-37; SPEC:191-216|same|
|both|trusted-inputs, run-completes meaning|SPEC:195,208; grade.py (participant_steps, emulate)|same|
|both|red build, host-tests, trusted-inputs: rest not run|grade.py (main); labkit results.py stop_after|same|
|both|wrong read charged by what preceded; "page N" logical except program-once physical|SPEC:211-212; cargo.py:946-981|same|
|both|run.sh, `CC=clang`, sample cases are known answers|run.sh:10; TRUSTED:110|same|
|both|Run button; output folder and files; new seed each run|panel.js:422; ide/README.md:49; grade.py:76,320|same|
|both|log line format and fields; kinds|SPEC:117-130; Bench:93,174,212,445,561,641; runs cl06-pod5|added: reads show stored=1 (cargo.py:811)|
|1|E6: page 84 cut, read is old|cl06-pod5 ref1|same|
|2|E6: page 7 cut, read is old; E7: sector marked before the answer|cl06-pod5 ref2|same|
|both|what the twin cannot see|SPEC:403-405|same|
|1|where to start: order and checks that turn green|SPEC:27-29,193-208; DELTA-cl06 (Starters)|derived; not flown step by step|
|2|where to start: order; which are green only until changed|MEASUREMENTS:60; DELTA-cl06; SPEC:205-207|derived; not flown step by step|
