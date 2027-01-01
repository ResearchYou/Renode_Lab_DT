# For the next image (after `cl10`)

From the first round: twelve sessions, six a level, all passed (1 January 2027, `cl10`). None of this is wrong in `cl10`,
so it waits for an image that has another reason too: a changed hint or requirement needs a new round.

Two first runs were lost to the starter, not to the task:

1. `firmware/src/cl_ftl.c` (level 1) does not include `cl_pure.h`, whose functions every solution calls there. Ana and Darius
   lost their first run to "implicit declaration of `cl_check`" and "incomplete type `enum cl_kind`". Add the include.
2. `cl_flash.c`, `frame()`: `len` is the length of both directions. Ioana passed 0 for a program, the chip ignored the frame
   (`IGNORED command=0x02 length=4` in `chip.log`) and R1, R2, R3 and R8 failed. Say "a program passes `tx` and
   `len` = `CL_PAGE`" in the comment.

Statement, both levels:

3. `cl_check` repairs the page it is given. The table says it ("bytes 6..197 of `page` as packed"), three of six read over it.
   One sentence of its own: "`cl_check` corrects `page` in place".
4. Define at first use: `lpn` (used in the prototypes before "Terms"), *place* (used before "The pure functions"), FTL and SPI.
   Say that bit 0 of a byte is its least significant bit.
5. A torn page is not blank and cannot be programmed again before an erase: say it under "What a power cut leaves".
6. Examples: E2 as a small picture of check bits and protected bits; one flip in a data bit with its syndrome and parity
   (Sofia compared the recomputed parity bit, which depends on the data); a page cut after 202 to 249 bytes that does decode
   (E5 has one that does not).
7. Level 2: a collection cut at each step (copy cut, erase cut) with the copies the depot takes; a victim must have stale
   pages, a low number of live ones is not enough (Sofia's loop erased two sectors for ever).
8. The page format and its examples nearer to the top: Darius, Andrei and Ioana call the statement long.

Report:

9. "request N was never answered": show the last chip events before it (the repeating `ERASE`/`PROG` pair is the answer).
10. The seed beside the score; a note at level 2 that one green run is one seed.
