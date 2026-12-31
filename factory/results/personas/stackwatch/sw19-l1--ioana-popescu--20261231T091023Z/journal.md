# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md once. It is a lot. Started with the pure functions as the "where to start" says: sw_check wraps crc32_ieee, record build fills the nine words and computes check, valid tests magic+check, newest picks highest sequence valid, next_slot picks first invalid or the oldest, boot frame little-endian plus CRC-8 poly 0x07. Guessed the CRC-8 loop from the classic bit-by-bit description. Let me run the host tests.
Result: all 22 sample cases PASS on the first check. Good, the CRC-8 and ring logic matched the examples.
Feeling: confidence 4/5, relieved. I typed almost the whole allowance this block (49 lines) so it cost me about 39 minutes, need to go slower next block.
Next: write watch.c: boot report and pump at boot, then fatal hook record + pump off, then acknowledgement.
## Block 2, ~min 39
Doing: starting watch.c with the boot path first (report, pump hold, ack callback). Reading jobs.c showed the fault reason and that context is in the stacked xpsr (IPSR), not k_is_in_isr since the handler itself is in handler mode.
Expect: build still fine; fatal hook still stub so crashes not recorded yet.
Result: host sample tests still 22/22 pass. Wrote 37 lines, cost 29.6 min; did not have allowance left for the fatal hook.
Feeling: confidence 3/5, still unsure how to get pc/lr for panic if esf is NULL.
Next: add the fatal hook record writing and pump off, then run the twin.
## Block 3, ~min 69
Doing: added the fatal hook: pump off first, mark faulted, fill sw_fault from esf basic frame (pc, lr, context from xpsr IPSR), job from sw_job_current, code from sw_panic_code for panic; for panic with esf NULL I guessed说吧 return_address(2)/(3). Build seq from newest+1, slot from sw_next_slot, write all nine words through sw_store_write.
Expect: build maybe; records for illegal and panic should appear, values may be wrong for panic.
Run 1: build failed because my static crc8 clashed with a Zephyr crc8 declaration -> renamed to sw_crc8.
Run 2: build failed: zephyr/arch/arm/exc.h not found -> removed the include; kernel.h already gives arch_esf.
Run 3: build PASS, host 61/61, and the twin passed every check (24/24): records, content, ring, boot report, safe-state, restart-hold, quiet-life. The return_address(2)/(3) guess for panic pc/lr was right.
Feeling: confidence 5/5, very relieved and a bit surprised it all went green. The first two build errors were my own doing (name clash and guessed header).
Next: none, task is done.
BLOCK DONE

