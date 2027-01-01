# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, cl.h, cl_pure.h, the stubs and the sample host suite. Terms I checked: `lpn` = logical page number (defined), CN128 = the chip, CRC-32 = IEEE reflected polynomial 0xEDB88320 (given). Renode README read; the chip is a 64 KiB SPI flash behind the bench, and `cl_bench_answer` is the only answer path.
Maths written down before coding:
- Positions p(i) are the non-powers of two from 3 up: 3,5,6,7,9,10,11,12,...; bit i is bit (i mod 8) of byte i/8, i=0..1983.
- Code word: check bits = XOR of p(i) for protected bits = 1; bit 11 = parity over protected ones + check bits so the total is even; bits 12..15 = 1.
- `cl_newer`: seq newer iff (int32_t)(seq - have_seq) > 0 (or !have).
Source: problem.md "The code word", "The pure functions".
Doing: writing `cl_code` (+ helper `code12`), `crc32` (needed by `cl_pack`) and `cl_newer` now; `cl_pack`, `cl_correct`, `cl_check` next.
Typing budget: block is 20 min, I will aim for ~30 typed lines.
Result: wrote `crc32`, `code12`, `cl_code` and `cl_newer` (file still has stubs for `cl_pack`, `cl_correct`, `cl_check` so it compiles). `typing-left` says 31 typed lines, block cost 20.7 min.
Feeling: confidence 3/5, frustration 1/5. The Hamming position indexing is clear from the table; I want to check it with the sample tests after finishing the other two functions.
Next: `cl_pack`, then `cl_correct`/`cl_check` sharing one syndrome helper, then `bash firmware/tests/run.sh` (via `check`).

## Block 2 (~min 21)
Doing: added `cl_pack`, `fixp` (syndrome + correction), `cl_correct`, `cl_check`. In `fixp` I first compared the computed parity bit of the stored page with the parity bit I would compute; expected `par = 1` for any single error.
Result: `check` gave 23/25, `correct_one` returned `CL_BROKEN`. Looking at the maths: the check bits depend on the data, so when one protected bit is flipped, my recomputed check bits change by `pos`, and the change of the recomputed parity bit is `1 XOR parity(popcount(pos))`, not always 1. My `!par` test was wrong.
Fix: use the parity of the *stored* codeword (protected bits + stored bits 0..11), which is even when clean and odd after one flip. That is the standard extended-Hamming rule. `check` now 25/25.
Feeling: confidence 4/5, frustration 2/5. Good catch from the test; I should reread the depot's "code word speaks first" again when writing the FTL.
Next: the SPI driver: status, write enable, program, erase with busy wait.

## Block 3 (~min 53)
Doing: wrote `status_raw` (`05`, 1 byte in), `wait_ready` (poll bit 0, sleep 500 us, bounded at 20 ms for program, 500 ms for erase per the 3 ms / 400 ms maxima), `write_enable` (`06`, exactly 1 byte), `cl_flash_status`, `cl_flash_program` (`06` then `02` + 4-byte header + 256 data) and `cl_flash_erase` (`06` then `20` + 4-byte header with sector*16 address). After busy ends I read status again and return `!(status & 0x04)` for the fail bit.
Expect: it compiles; I cannot test the driver alone yet because `cl_start` still sleeps forever.
Feeling: confidence 3/5, frustration 2/5. The starter's `frame()` takes the header and data in one transaction, which matches "a frame runs from chip select low to high"; I am unsure whether a zero-length second buffer is harmless for `06` and `20`, but the starter wrote `frame` for this.
Next: `cl_start` mount by the depot's rule, a RAM map, then out-of-place `cl_write`/`cl_read`.

## Block 4 (~min 75)
Plan written down:
- Mount by the depot's rule: scan all 256 physical pages (marked sectors included, since the depot includes them in "decodes"); `cl_check` already applies "code word speaks first", corrects one place, then checks CRC and lpn<96. For each lpn keep the page with the highest `seq` using `cl_newer`.
- Marked sector = byte 255 of its page 0 != FF. Never use its pages for writes.
- Free list: pages that are blank and not in a marked sector. Level 1 needs no erase (96 logical pages, 124 writes, 14 good sectors = 224 pages).
- Sequence: start at max seq seen + 1, count upward; never wrap.
Doing: writing `all_ff`, the static tables and `cl_start` (mount + free list). `cl_write`/`cl_read` next block.
Feeling: confidence 3/5, frustration 2/5. I am slightly worried about the 1 s mount limit and scanning 256 pages, but each page is one 260-byte SPI frame at 10 MHz.
Next: `cl_write` (out-of-place, pop a blank page, pack, program, update map) and `cl_read` (map -> read -> `cl_check` -> data).
Result: wrote `all_ff`, static map/free tables, and `cl_start`. `typing-left`: 43 typed lines this block.
Feeling: confidence 3/5, frustration 2/5. I notice `cl_start` reads every page twice for the 16 sector page-0s (once in the mark loop, once in the scan); that is harmless but I could remove one later if mount is slow.
Next: finish `cl_write` and `cl_read`, then the first `run-twin`.

## Block 5 (~min 104), run 1 coming
Doing: `cl_write` pops a blank page from the free list, packs with the current `next_seq`, programs; if the fail bit is set it drops that page and tries the next blank; on success it advances `next_seq` and updates `live`. `cl_read` returns `CL_EMPTY` if no live page, else reads the live physical page, runs `cl_check` (which corrects a flip), checks the lpn matches, and copies bytes 6..197.
Expect: build and host-tests green; answers/stored/program-once/marks/durable/torn/correct/image may have faults I can read in the report.
Feeling: confidence 3/5, frustration 2/5, a bit of first-run nerves about the SPI frame lengths and the 1 s mount limit.
Next: run-twin and read output/report.html from the top.
Result: run 1 passed everything: 24/24, all 12 checks green (build, host-tests 235/235, trusted-inputs, run-completes, answers, stored, program-once, marks, durable, torn, correct, image).
Feeling: confidence 5/5, frustration 1/5. I am surprised it passed on the first run; the Hamming parity mistake from block 2 was the only real bug, and reading the depot rule literally paid off. One thing I note for the lab: the statement is long and `LPN` is used in the prototype table (`lpn`) before the term "logical page number" is spelled out, and "place" in the pure-functions table needed careful reading; otherwise every term is defined.
Next: session passed; write feedback.json.

