# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, then watch.h, watch_io.c, jobs.c, test_pure.c. Straightforward record/ring/report spec. One realism note for the mentors already: `watch_io.c` polls a modelled "busy" register with a 32 us register spin and serialises writes with irq_lock; on real STM32F4 I would program flash/EEPROM with a driver and a real busy flag, and `sw_store_write` locking IRQs for 500 us in a handler is plausible but crude. Also Zephyr's `k_panic()` gives the fatal handler `esf == NULL`, so getting pc/lr for a panic needs a stack look; that is the only non-obvious part. Pure functions written, `check` 22/22 green. Wrote watch.c: report at boot, ack sequence with CRC stored in words 64/65, pump hold until ack ISR, fatal handler pump-off first then record, next slot cached at boot. For panic I guessed PSP frame layout and stack-scanned for the caller LR, with a debug dump.
Expect: build green, host tests green; record-content for panic may fail if my pc/lr guess is off.

## Block 1, after runs (~min 34 by typing meter)
Doing: first build failed on my static `crc8` colliding with Zephyr's `zephyr/sys/crc.h` symbol, renamed to `sw_crc8`. Second build failed: `esf->basic` is a struct in Zephyr 4.4.1 (`esf->basic.pc`, `.lr`, `.xpsr`), not an array. Third run: 21/24, only record-content failed: the panic life reported kind 1. Surprise: `k_panic()` through the SVC path gave me a non-NULL `esf` whose stacked pc/lr were already in the expected panic range (pc 08003120 in sw_panic_here, lr 080004df in sw_panic_call). Fixed kind detection with `reason == K_ERR_KERNEL_PANIC` and `code = sw_panic_code()`.
Result: 24/24, all checks green on seed 2018213020. Host suite 61/61.
Feeling: confidence 5/5, frustration 1/5 (two silly compile errors, one real semantic gotcha).
Mentor notes: students will hit the `crc8` name clash and the ARM `basic` struct layout; the latter is Zephyr-version-specific and the lab should mention it. The panic `esf` being non-NULL is nice but not what stock Zephyr docs lead you to expect for `k_panic`; my PSP-stack fallback was never exercised. Realism: `sw_store_write` spinning 500 us with IRQs locked in an ISR is not how I'd write flash on nRF91 (I'd use a deferred write or reserve a word and queue it), and a 36-word store read at boot would be slow on real flash (though here it is MMIO). Everything else (stacked LR/PC, context via xPSR, ring of four slots, ack word with CRC) matches real Cortex-M practice.
Next: done.

