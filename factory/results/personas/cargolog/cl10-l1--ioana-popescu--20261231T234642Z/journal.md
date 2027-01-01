# Journal of Ioana Popescu

## Block 1 (~min 0-33)
Read problem.md from top to bottom, then looked at the firmware stubs. This is a lot: flash chip, sectors, power cuts, Hamming code word. Decided to start with the pure functions like the statement says. Wrote crc32, cl_code, cl_pack and cl_newer in cl_pure.c. The code word loop over positions 3..1995 skipping powers of two took me a while to get right (source: problem.md "The code word"); I used __builtin_popcount for the parity bit, hope that's okay on the host compiler and on Zephyr. cl_correct and cl_check are still stubs, so I did not run the tests yet. Feeling: confidence 2/5, a bit anxious about the bit indexing in cl_code. Next: implement cl_correct and cl_check, then run `check`.
BLOCK DONE

## Block 2 (~min 33-70)
Wrote a static decode() helper and cl_correct. It computes the syndrome by XOR-ing the non-power-of-two positions of set protected bits, checks the overall parity bit, and fixes either a protected bit, a check bit or the parity bit. Spent almost the whole block on this and hit the 50-line allowance before writing cl_check. Did not run anything yet. Feeling: confidence 3/5 about cl_correct, worried the typing limit is eating my time. Next: write cl_check, then run `check` to see if the host tests pass.
BLOCK DONE

## Block 3 (~min 70-90)
Doing: wrote cl_check: returns CL_BLANK for all FF, then decode(), then checks CRC-32 and lpn < 96 (source: problem.md "cl_check" and "The depot's rule").
Result: `check` passed all 25 sample cases on the first try. Big relief!
Feeling: confidence 4/5, still worried about the firmware part and the time left.
Next: write the missing flash driver functions (status, program, erase with busy wait).
BLOCK DONE

## Block 4 (~min 90-111)
Doing: implemented cl_flash_status (cmd 05), write_enable (06), wait_ready polling busy bit 0 with k_sleep(K_MSEC(1)), cl_flash_program (02) and cl_flash_erase (20), returning false if status fail bit 2 is set (source: problem.md "The chip CN128").
Feeling: confidence 3/5; not tested on the twin yet, only the host suite ran earlier. Slightly nervous about the 256-byte SPI frame and whether busy polling is long enough for erase.
Next: write cl_ftl.c: scan the chip at start, build the live map, allocate blank pages, write out of place, read with cl_check.
BLOCK DONE

## Block 5, pre-run (~min 110)
Doing: wrote cl_ftl.c. cl_start scans all 16 sectors, sees marked sectors by byte 255 of page 0, keeps a free list of blank pages only from unmarked sectors, and rebuilds the live map with cl_newer over all CL_GOOD pages (marked included, like the depot). cl_write allocates the next blank page, packs with next_seq, programs, then answers DONE. cl_read reads the live page and returns its data through cl_check (source: problem.md "The depot's rule", "Where to start" steps 3-5).
Expect: build and host tests should pass; probably some checks fail and I'll read the report.
Result: build and host tests PASS (235/235), but R2 failed ("answered done, not on the chip") and chip.log said `IGNORED command=0x02 length=4`. I passed len=0 to frame() for the program data! Fixed it to CL_PAGE.
Feeling: confidence 2/5, a bit silly mistake, but the log explained it clearly.
BLOCK DONE

## Block 5, after run 2 (~min 145)
Doing: fixed the program frame length bug in cl_flash.c and reran the twin.
Result: everything passed, 24/24, 12/12 checks. Both R9 (235/235) and all the run rules are green, including the flips, cuts and final image. I am surprised it all passed on the second run after the frame fix.
Feeling: confidence 5/5, relieved and happy. The task was much bigger than the previous labs, and the Hamming code word was the hardest part to understand, but the statement was detailed and the report messages were clear.
Next: session done, write feedback.json.
BLOCK DONE

