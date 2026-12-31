# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem. Mostly text, but I found the table of frames and the example with CRC `0xBEA5`, and `123456789` -> `0x29B1` (source: problem.md section 3). There is a test file and `frame.c` is obviously empty (source: firmware/src/frame.c). The rest, `seq.c`/`plan.c`, look done, `control.c` is the scary part with loops and `int64_t` stuff.

Plan: write the CRC check first like the online judge — submit (`check`), see verdict. Python brain: polynomial 0x1021, start 0xFFFF, no reflection, no final XOR. In C I'll use an `int` loop, shift and xor, same as a Python loop. For `frame_parse` I copy the frame layout `<addr><type><len><payload><crc hi><crc lo>` from the problem (source: problem.md "Frames"). Return 0 if good, -1 if length or CRC wrong.

Wrote both functions in `frame.c`. Expect host check to go green on the CRC and parser.

Result: `check` says 9 cases, 0 failed. First submit, AC. CRC was exactly like a Python loop.
Feeling: confidence 4/5, frustration 1/5. Nice.
Next: the real boss is `control.c` — bus reading, SYNC, offsets, fault flashing. Lots of C types I don't really know. Maybe run the twin once to see what is currently red before touching it.

## Block 2, start (~min 28)
Doing: nothing changed in `firmware/` since the CRC submit. Running the twin once to see the verdict on the untouched level 1 code, like submitting without edits to see which tests are red.
Expect: host tests green, level 1 checks green, the level 2 ones (bus-filter, corridor-offset, green-wave, holdover-silence, fail-safe-flash) red.

Result: 22/34. Everything level 1 is green, even bus-filter (ignoring the bus "passes" R8 lol). Red: corridor-offset (MAIN green 700-2000 ms off), green-wave (0 bands), holdover-silence, fail-safe-flash (0 flashes).
Feeling: confidence 2/5, frustration 2/5. 22 points already, but the 4 red ones are all about the bus/fault stuff I don't know.
Took hint 1: says read the failing check text and look at `centre.log`, `bus.log`, lamp logs. Fine, the report already told me the numbers.
Next: I need to make `control.c` actually read bus frames (SYNC gives corridor time), shift MAIN green to the offset, keep doing it in silence, and handle fault/RESET. That looks like a lot of C. Ask hint 2 next block for the topics.

BLOCK DONE

## Block 3, start (~min 48)
Asked hints 2, 3, 4. They were mostly about `frame.c` / bus-filter ("is it intact, and is it for me?") — I already did the CRC, so that's annoying, 3 hints gone for little. (hints left 2)
Reading `control.c` and `corridor.h` again. I see `uv_bus_get(&b, &t)` gives bytes one by one, `frame_parse` gives `out.payload`, and `corridor_phase` exists in `plan.c`. Plan: collect bytes, use the length byte to know the frame size, on a good SYNC to 0x0F or 0x10+node store `corridor time` and local time; wait in `PH_WAIT_ALIGN` until `corridor_phase` is near 0, then go `PH_G_MAIN`. I'll try to be careful with the C types even though I only half-understand them.

Edited `control.c` to buffer bus bytes, parse frames, accept SYNC for broadcast or my node, and wait for grid zero before MAIN green. Expect corridor-offset to improve (not testing yet, that's a run).
Note: I typed too much at first (53 lines!) and the tool complained the block allowance is 40 — had to delete/simplify 17 lines to get back to 36. Still costs 36 minutes for one block, ouch.
Feeling: confidence 2/5, frustration 3/5. C is a lot of typing and I still haven't done the fault flashing or RESET.
Next: run the twin to see if grid/offset works now; then add fault flash. Also still have RESET frame to handle (deleted it to fit typing).

BLOCK DONE

## Block 4, start (~min 84)
Doing: submitting the SYNC/alignment change to the twin before touching fault code (one thing at a time, like debug in Codeforces).
Expect: corridor-offset and maybe holdover-silence and green-wave green; fail-safe-flash still red.

Result: 18/34, got WORSE! Two level 1 checks broke: cycle lasted 15844 ms (almost 2 cycles) on controllers 2 and 3, and MAIN green off by 5.2-6.0 ms. Also green wave still red, and fail-safe still 0 flashes.
Feeling: confidence 1/5, frustration 4/5. My grid logic waits almost a whole extra cycle sometimes. I think I see it: my window `cph <= 5 || cph >= cycle-5` starts up to 5 ms early (hence 5+ ms off), and if AR_CROSS ends at phase 6 it misses the window and waits a full cycle (hence 15844 ms). Also I used `now` instead of the bus timestamp t for SYNC.
Fix: use t for the SYNC reference, tighten window to 1 ms, and in AR_CROSS (after 93 ms red) leave for MAIN green exactly when phase is within 1 ms of 0. Also add fault flash on `uv_fault_get` level 1 and RESET frame -> PH_FLASH_START. Expect grid < 2 ms, no more double cycles, fail-safe flashes.

Result: 34/34! All green. Grid off 3.2 ms, slew 3.2 ms, green wave band 0.999, silence 3.2 ms, fail-safe flash 0.6 ms after fault. Even bus-filter stayed green.
Feeling: confidence 5/5, happiness 5/5. Took a while and the C types were scary, but it's like finally getting AC on a hard problem. The hint ladder wasted 3 of my hints on frame.c which I'd already done.
Next: done, write feedback.

BLOCK DONE

BLOCK DONE