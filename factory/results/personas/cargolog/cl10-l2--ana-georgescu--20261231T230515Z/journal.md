# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the whole statement once, then the starter `cl_ftl.c`, `cl_flash.c`, `cl_bench.c` and the host test.
Observations for the lab owners:
- The chip model is clear and the page format / depot rule is unambiguous. The starter's `cl_pure.c` looks correct at a skim (extended Hamming with overall parity, CRC-32 reflected, torn-page behaviour matches the depot rule).
- `cl_ftl.c` is level 1: mount rebuilds `loc[]` and `live[]`, appends out of place, never erases, returns `CL_FULL` after the blank sectors run out.
- Real-hardware note: `cl_flash.c` ignores SPI errors and `k_sleep(K_TICKS(1))` polling is 500 us; on real nRF52 I would use a proper busy timeout and a device-ready check. On the twin that is fine because the model is trusted.
- I will keep one fully-blank spare sector, erase only sectors with `live[s]==0`, run a minimum-live collection when the spare count gets low, mark and retire any sector whose program/erase sets the fail bit, and give collection copies fresh sequence numbers so the depot has no equal-seq ambiguity.
Plan: run the untouched starter once to have the baseline report, then rewrite `cl_ftl.c`.

## Block 1, baseline run 1 (~min 5)
Ran the untouched starter (seed 971665915). 28/33: `answers` fails at write 429 (answered `full`), `double` fails on a read after two flips. Everything else green, as the statement said. Plan shows 1 factory-bad sector, 1 program failure, 1 erase failure, 3 erase cuts, 6 program cuts, 2 late cuts, 6 single flips and 4 double flips. Program busy time in the log is 400 us; read/erase timing I still need to check once erases happen.

## Block 1, run 2 (~min 14)
Doing: rewrote `cl_ftl.c`: bitmap of non-blank pages per sector, resume a half-used sector as the open sector, collection of the unmarked live sector with the fewest live pages, copies get fresh sequence numbers, retire (mark + stop using) any sector whose program/erase fails, keep 3 spares, and refuse to collect a sector holding a double-flipped live page.
Expect: `answers` green; `double` green (damaged instead of wrong/empty); `durable`/`torn`/`image`/`retire`/`program-once`/`marks` stay green. Risk: erase count and answer-time under the 400 ms limit, and a cut in the middle of collection.
Typing: 111 lines this block.
Result: 33/33 (seed 1266066829), every check green; 0 broken. The program failure at write ~71 and the erase failure near the end were both retired correctly, and the cuts during programs and erases in collection did not break durability/image.
Feeling: confidence 4/5, satisfaction 4/5. It worked on the first attempt, but one seed is one draw and the statement warns about new seeds; I want a second draw before I call it calibrated. Realism notes for the lab owners: no SPI error path or busy timeout in `cl_flash.c` (`k_sleep(K_TICKS(1))` polls forever; on real hardware I would add a timeout and check the SPI return value); the "every page unreadable" cut-erase state is a nice touch.

## Block 1, run 3
Doing: no code change; re-running to check another seed's placement of failures, cuts and double flips.
Expect: 33/33 again; if something breaks it will be a rare interaction of a cut with collection, retire or the double-flip page.
Result: 33/33 again on seed 1151632754, 0 broken. Both the program-failure sector and the erase-failure sector were retired, all cuts recovered, and the erase count and 400 ms answer limit stayed green.
Feeling: confidence 5/5, frustration 1/5. Solved quickly; the lab is realistic in its failure model. Mentor notes: students will struggle most with collection cut-safety (copy before erase, fresh sequence number or tolerate equal copies) and with not returning old data after a double flip. The starter's `cl_flash.c` hides SPI errors and has no busy timeout; worth explaining as twin simplification.

BLOCK DONE