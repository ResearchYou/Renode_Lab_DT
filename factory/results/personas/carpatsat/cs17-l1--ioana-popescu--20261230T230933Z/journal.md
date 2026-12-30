# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem statement once. It's a lot. I know the CCSDS header from the table:
version/type/APID in bytes 0-1, seq flags/count in 2-3, length in 4-5. I'll start with ccsds.c
and housekeeping.c, the two simplest files, using the exact byte layouts from "Packet layouts".
Not sure about the bit packing, I'll use shifts and masks carefully.

## Block 1, before run 1 (~min 15)
Doing: implemented ccsds_build, ccsds_parse and hk_fill from the tables (source: problem.md
"Packet layouts"). ccsds_build puts APID 0x02A, seq flags 3, and length = data bytes - 1 = n.
Expect: build and maybe the host tests for ccsds/hk pass; the other files still return empty.
Result: builds. Host suite 18/66 right. All the build-* lines show expected header starting
00 2a but I produced 02 2a. I misread the APID bit packing: version/type/sec are 0, so the
first byte is 0x00 and the APID's 11 bits sit in the low 3 bits of byte 0 plus byte 1
(0x02A fits in byte 1). My hk_fill cases probably passed (18 right).
Feeling: confidence 3/5, a bit embarrassed about the header, easy fix though.
Next: change out[0] to 0x00 and continue with telecommand.c, modes.c.
BLOCK DONE

## Block 2, before run 2 (~min 38)
Doing: fixed ccsds header byte 0 to 0x00 (source: report from run 1). Wrote tc_check
following the 7 checks in order, filling out fields when n >= 12, HMAC over bytes 0..11
(source: problem.md "Telecommand checks in order"). Also wrote modes_step/modes_switches
with 10 calm / 3 fast consecutive rate reports and the switch table (source: problem.md R7-R10
and starter comment). I update last_counter for codes 0, 5, 6 only after the counter check.
Expect: host tests for telecommand mostly green; modes still empty (I reverted modes.c to
the starter to stay under the typing allowance, will do it next block).
Feeling: 3/5, the counter/window wrap is the part I'm least sure about.
Result: 49/66 host cases right, up from 18. All failing names are modes-* (expected, modes.c
is still starter). So ccsds, hk and tc seem okay, including APID fix. Bench still not run.
Feeling: confidence 4/5 now, they only fail on the empty modes file.
Next: write modes.c next block, then run again.
BLOCK DONE

## Block 3, before run 3 (~min 65)
Doing: wrote modes.c: SAFE trip on eps_new && soc < 80; leave SAFE only on leave_safe;
DETUMBLE counts 10 consecutive rate_new with rate < 200; NOMINAL counts 3 consecutive
rate_new with rate > 500; reset the other counter on a non-qualifying report and clear counts
on mode entry (source: problem.md R9 and starter comments). Switches from the mode table.
Expect: all 66 host cases green, and the bench starts for the first time.
Feeling: 4/5.
Result: 66/66 host cases green, then the bench ran and ALL 11 checks passed, 24/24. R1 worst
19 ms, R3 worst 95 ms, R7 35 ms, R8 35 ms, R10 35 ms, bus max 20 frames/s. I'm surprised it
worked on the first full bench run. Now I can answer the exam questions about why the order
length/APID/MAC/counter matters.
Feeling: confidence 5/5, relieved.
Next: session done.
BLOCK DONE

