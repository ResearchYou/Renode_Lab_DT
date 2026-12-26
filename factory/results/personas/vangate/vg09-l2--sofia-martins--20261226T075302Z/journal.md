# Journal of Sofia Martins

## Block 1, start (min 0)
I read problem.md and the firmware. Level 1 files (gw_e2e.c, gw_cluster.c, gw_doors.c) are already filled; the TODOs are level 2 in gw_isotp.c, main.c and gw_uds.c. Terms I had to look up / that are not defined in the statement: ISO 15765-2, PCI, SF/FF/CF/FC, BS, STmin, P2, VIN, DID, NRC, UDS. The statement defines the behaviour I need even if it does not expand the abbreviations.

Math for the long answers:
- VIN response length = 3 + 17 = 20 bytes. One FI (6 bytes) + ceil((20-6)/7) = 2 CFs (6+7+7=20).
- Drops response length = 3 + 12*4 = 51 bytes. 6 + 7*7 = 55 >= 51, so 1 FF + 7 CFs, last CF has 3 data bytes and 4 zero padding.
- Pattern length 3 + 115 = 118 bytes = 6 + 16*7, so 16 CFs, N sequence 1..15,0.
- FF: byte0 = 0x10 | ((len >> 8) & 0x0F), byte1 = len & 0xFF, then 6 payload bytes.
- CF: byte0 = 0x20 | N, N = 1,2,...,15,0, then up to 7 bytes; zero fill the rest.
- FC: byte0 = 0x30 | S, S=0 continue, S=1 wait, S=2 abort; BS = byte1; ST = byte2.
- ST conversion: 0x00..0x7F -> value*1000 us; 0xF1..0xF9 -> (value-0xF0)*100 us; everything else 1 ms.

Doing: first the two level-2 DID answers in gw_uds.c (VIN and drops), then the first/consecutive frame part of vg_isotp_tx_next and vg_isotp_stmin_us.
Expect: compiles, but multi-frame sending still incomplete until tx_fc and main.c are done.
Feeling: confidence 2/5 (C pointers/structs are slow for me), frustration 1/5.
Next: write the code, then check typing-left.

## Block 1, end
Did: wrote VIN and drops answers in gw_uds.c (big-endian shifts for the 12 counters), FF/CF logic in vg_isotp_tx_next, and STmin conversion in vg_isotp_stmin_us.
Typing-left said 54 typed lines of 60, block costs 36 minutes.
Expect: gw_isotp_tx_fc and main.c still TODO, so not run yet.
Feeling: confidence 2/5, frustration 2/5 (the line budget is tight; I had to keep the code compact).
Next: tx_fc and diag_thread.
BLOCK DONE

## Block 2, start (min 36)
Doing: vg_isotp_tx_fc (parse 3S BS ST: S=0 continue and store BS/ST, S=1 wait and change nothing, S=2 abort) and the diag_thread loop in main.c: after a frame, if waiting_fc take the next frame from diag_fc_q; otherwise wait STmin before the next consecutive frame. I will also purge stale FC frames before a new answer.
Expect: host tests for isotp and uds should pass; the shift may still reveal timing issues.
Feeling: confidence 3/5, frustration 2/5.
Next: edit, check typing-left, and if under 60 run the twin.

## Block 2, run 1 (~min 58)
Typing-left before run: 49 typed lines of 60, block costs 32.7 minutes.
Ran: run-twin (first run, seed 465778544).
Result: everything passed: 230/230 host cases, 14/14 checks, 23/23 points, run-completes reached 30 s. UDS 0x22 reads (VIN, drops, software version, unknown DID) passed, P2 max latency 340 us. Firewall/door/cluster/timeout all green.
Feeling: confidence 5/5, frustration 1/5. I am surprised it worked on the first run; the ISO 15765-2 frame sequence and the STmin wait were the parts I was least sure about.
Note for feedback: the problem text is long and uses many abbreviations (ISO 15765-2, PCI, SF/FF/CF/FC, BS, STmin, P2, DID, NRC) without expanding them; I could infer them from context but a short glossary would help an Erasmus student. The level 2 section says "Everything of level 1 is given" but the level 1 section still reads as an instruction to write it, which confused me until I opened the files and saw they were already filled.
Next: the session goal is reached; waiting for the feedback prompt.
BLOCK DONE

