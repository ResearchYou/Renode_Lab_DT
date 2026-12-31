# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first: main.c, watch.h, watch_io.c, jobs.c. This is Zephyr, not STM32 HAL — `k_sys_fatal_error_handler` is the hook, and there's a "bench" at 0x50000000 behind sw_store_read/write. Then skimmed problem.md: crash recorder in non-volatile "store" (128 words), 4 slots x 9 words, CRC-32, boot report with CRC-8. No Renode devicetree stuff needed, just the given API. Seems like a pure-C state machine problem, my kind of thing.
Plan: knock out watch_pure.c first (CRC, record build/valid, ring slot logic, boot frame), run `check` to see the host tests green, then do watch.c (boot report + pump hold + fatal hook + ack).

## Block 1, check (~min 6)
Wrote watch_pure.c: crc32_ieee for sw_check, record layout, validation by magic+CRC, ring newest = max seq among valid, next slot = overwrite oldest valid or first invalid, CRC-8 poly 0x07 bitwise for the frame. `check` returned 22/22 PASS on the first try. Good.

Now wrote watch.c in one go: boot reads the ring, sends the 39-byte report, and if word 64 (my "unacked" flag) is set keeps the pump off and registers the ack callback (callback clears the flag and turns pump on). Fatal hook: pump off immediately, kind from K_ERR_KERNEL_PANIC vs CPU exception, pc/lr/context from the stacked esf, xPSR IPSR for interrupt vs thread, job from sw_job_current when in thread, next seq from newest valid record, write 9 words, set unacked word, idle. Not sure how panic reports esf — let's see what the twin says.
Expect: build ok, host tests ok, maybe record-content trouble on panic if esf is NULL.

## Block 1, run 1 (~min 35)
Result: PASS on everything, 24/24, 11/11 checks, host tests 61/61. Panic esf actually carried pc/lr fine. Took one run and one `check` — 35 minutes spent mostly because the 123 typed lines pushed the block over the 70-line pace (35.1 min cost). The MPU/stack-overflow stuff in the problem was level 2, not needed here; actually kind 3/4/5 are only level 2. A bit too easy for a "hackathon" but fine — first try, no hints, no Renode quirks. The store API with 500 us writes is obviously not how you'd do this on real silicon (I'd use a backup SRAM region or an EEPROM/flash page with a HAL flash driver), and I have no idea why they call it a "twin" — it's just Renode. But the record/ring/frame spec was clear enough.
Feeling: confidence 5/5, frustration 1/5 (only the typing budget annoyed me).
Next: done, nothing left.
BLOCK DONE