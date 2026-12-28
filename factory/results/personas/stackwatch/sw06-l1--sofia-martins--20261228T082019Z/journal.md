# Journal of Sofia Martins

## Block 1 (~min 0-35)
Read problem.md, watch.h, tests and the given files. Wrote down the record layout and equations in my notebook: check is CRC-32 over 8 words (the given crc32_ieee works on bytes, 4 per word); boot frame is 39 bytes, byte 38 is CRC-8 poly 0x07 start 0 over bytes 0..37; slot pick takes lowest invalid slot, else lowest sequence.
Wording notes: "torn" is used in the examples without being defined; I assumed a torn record fails `sw_record_valid`. "SOF" is not defined but clearly the 0x5A start byte. "pc"/"lr" are only explained as stacked program counter / link register. "check" is described as CRC but CRC itself is never spelled out (thankfully the statement gives the polynomial and the host header gives crc32_ieee).
Did: implemented all six pure functions in watch_pure.c.
Result: `check` ran the native sample tests: 22 of 22 PASS.
Feeling: confidence 3/5 (pure maths good, still nervous about the board part and struct/pointer plumbing), frustration 2/5 (undefined "torn" and abbreviations).
Next: read the board interface and plan sw_app_start, then the fatal hook.
BLOCK DONE

## Block 2, run 1 (~min 35)
Doing: wrote watch.c. At boot: read the four slots with sw_store_read, find newest, send the 39-byte frame, and keep the pump off if newest sequence is not in my acknowledgement word at store word 64 (tag A5A5 + seq); otherwise pump on. Register sw_on_ack(ack_isr); the callback stores the tag|pending_seq and turns the pump on. In the fatal hook: pump off first; kind PANIC if reason K_ERR_KERNEL_PANIC else ILLEGAL; pc/lr from esf->basic.pc/lr; context from stacked xPSR bit 8:0 (nonzero = was in an interrupt); job 0 in interrupt else sw_job_current(); read ring, sequence = newest+1, pick sw_next_slot, build and write nine words.
Expect: record written, boot report and ack/hold should work; panic pc/lr and interrupt context are my guesses and I added a printk to inspect reason/esf/return addresses.
Feeling: confidence 2/5, frustration 3/5 (struct arch_esf layout and panic pc are not explained anywhere in the statement).
Next: run seed 1 and read bench.log.

Run 1: build failed: `crc8` conflicts with the Zephyr header declaration. Renamed my helper to `sw_crc8_at`. (I did not know Zephyr already declares a `crc8`; the compile error taught me.)

## Block 2, run 2 (~min 45)
Doing: renamed the helper and ran the twin again.
Expect: build and host tests green; board checks to see.
Result: all 24/24 points, 11/11 checks, 61/61 host cases. bench.log showed panic, illegal_t and illegal_i lives, ring wrapping, an unacknowledged boot and later ACK writes; record pc/lr matched the panic interval (pc 080030ac, lr 080004df) and interrupt record had context 1, job 0.
Feeling: confidence 4/5 (relieved; still surprised esf was not NULL for panic), frustration 1/5.
Next: remove my debug printk and rerun once to confirm the clean file.

## Block 2, run 3 (~min 45)
Doing: deleted the debug printk line from the fatal hook (no behaviour change).
Expect: same all-green result on another drawn seed.
Result: seed 248453719 also 24/24 points, 11/11 checks, 61/61 host cases. Both drawn seeds pass, including all check families.
Feeling: confidence 5/5, frustration 1/5. The lab is solvable once the board interface is understood, though the esf layout, "torn", and panic context were never explained in the statement and I had to guess/learn from the compiler.
BLOCK DONE

