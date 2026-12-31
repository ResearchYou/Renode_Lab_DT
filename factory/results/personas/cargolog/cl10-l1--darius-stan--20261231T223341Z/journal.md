# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the statement for examples. This is C, not Python, great. The "Where to start" says do the pure functions first, so I tried that. Took hint 2 about the code word (source: hint 2) and copied its walk-over-1984-bits idea into cl_code with a for loop. Also wrote cl_newer as a one-liner (source: problem.md example E4). Left the other functions as stubs for now.
Result: ran `check`. The code tests all passed (code_none, code_bit0, code_bit1, code_bits0_1, code_bit4, code_bit1983) and newer passed. pack/correct/check fail like expected since still stubs.
Feeling: confidence 3/5, frustration 2/5. Cool that check gives instant verdict like Codeforces.
Next: implement cl_pack (need to figure out CRC-32 in C) and the rest.
BLOCK DONE

## Block 2, check 2 (~min 21)
Did: took hint 3 (source: hint 3) and wrote cl_pack with a CRC-32 loop (polynomial 0xEDB88320 from problem.md), then cl_correct using the code-word XOR / parity trick from the hint. Left cl_check for next.
Result: `check` now 19/25. All code, pack, correct and newer cases pass. Only check_* fail because cl_check is still a stub.
Feeling: confidence 4/5, frustration 1/5. That hint basically gave the answer, nice.
Next: write cl_check, then deal with the flash driver and FTL.
BLOCK DONE

## Block 3, check 3 (~min 55)
Did: wrote cl_check using cl_correct first, then CRC and lpn<96 (source: problem.md "The depot's rule" and hint 3). Then read cl_flash.c, cl_flash.h and cl_ftl.c to see the stubs.
Result: `check` 25/25, all green! host-tests should be good now.
Feeling: confidence 4/5, frustration 2/5. Pure functions were actually okay. The driver part looks scary with `spi_transceive` and `frame`, but there are helpers already.
Next: fill in cl_flash_status, cl_flash_program, cl_flash_erase. Need write enable 06, page program 02 (260 bytes), wait busy, check fail bit. Erase probably not needed level 1 but maybe implement anyway.
BLOCK DONE

## Block 4, driver (~min 75)
Did: filled in cl_flash_status (05 read 1 byte), write_enable (06), wait_busy loop sleeping 1 ms while bit0 set, cl_flash_program using existing frame() with 02 header and 256 bytes, cl_flash_erase with 20. Check fail bit 0x04. Copied the pattern of the given cl_flash_read/frame (source: cl_flash.c given code and problem.md chip table).
Result: haven't run twin yet because cl_start still sleeps forever. Compiles? didn't test yet.
Feeling: confidence 3/5, frustration 2/5. Using `frame(hdr, 4, buf, NULL, CL_PAGE)` felt like guessing the argument order, but the given read does the same.
Next: write cl_ftl.c: scan chip at start, map of 96 pages, write out-of-place to next blank page avoiding marked sectors.
BLOCK DONE

## Block 5, run 1 (~min 103)
Did: wrote cl_ftl.c: cl_start reads all 256 physical pages, notes marked sectors from byte 255 of page 0, rebuilds the map from cl_check (highest seq), remembers used pages/next free page. cl_write packs to next free blank page outside marked sectors; cl_read checks and returns data (corrected by cl_check). Guessed NULL for unused out pointers in cl_check.
Result: build failed: `enum cl_kind` incomplete type. Forgot to include cl_pure.h in cl_ftl.c. Added the include.
Feeling: confidence 2/5, frustration 3/5. Classic C header thing, would be nice if the starter included it.
Next: rerun twin.
BLOCK DONE

## Block 5, run 2 (~min 110)
Result: built. ALL GREEN 24/24! R9 235/235, answers/stored/program-once/marks/durable/torn/correct/image all pass.
Feeling: confidence 5/5, frustration 0/5. Honestly surprised it worked first try after the include. Cool sim tho.
Next: done, writing feedback.
DONE

