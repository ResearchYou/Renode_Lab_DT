# Journal of Ana Georgescu

## Block 1, start (~min 5)
Read problem, header, harness IO/jobs and the host test once. Wrote watch_pure.c (crc32 over words, record build/valid, newest/next slot, CRC-8 boot frame) and a first watch.c: ack in two magic/seq/~seq store slots at 64..69, boot report sent immediately, pending-ack pump hold, fatal handler pump off then record then NVIC_SystemReset. For panic there is no exception frame, so I used __builtin_return_address(1)/(2) for pc/lr; likely the thing to verify on the twin. Note: NVIC_SystemReset is a real-hardware action while the twin does not grade a real watchdog, but the statement permits it.
Doing: run the host sample tests next.
Expect: all pure cases green.
Feeling: confidence 4/5, frustration 1/5.
Update: hit the block typing allowance while drafting, trimmed the code. Host check: 22/22 pure cases PASS.
## Block 1, run 1 (~min 20)
Doing: first twin run with full watch.c.
Expect: boot report and record should be structurally right; unsure about panic pc/lr without esf and about esf field name at build.
Feeling: confidence 3/5, frustration 1/5.
Result: build failed only: my static crc8 collides with a Zephyr crc8 symbol. Renamed to sw_crc8.
Feeling: confidence 3/5, frustration 2/5 (typing budget was annoying for one rename).
Next: rerun twin in block 2 to see actual behaviour.
BLOCK DONE

## Block 2, run 1 (~min 39)
Doing: rerun after renaming crc8 to sw_crc8.
Expect: builds, then see record/boot/report checks.
Feeling: confidence 3/5, frustration 1/5.
Result: build error: struct arch_esf has no member basic_frame in this Zephyr. Changed to direct esf->pc/lr/xpsr.
Feeling: confidence 3/5, frustration 2/5 (guessing Zephyr struct shape by build error).
Result: no member pc either; arch_esf shape is not what I assumed. I stopped guessing names and scan the raw esf memory for the 8-word stacked frame (pc/lr in flash, xpsr Thumb bit set and IPSR sane). That is uglier than idiomatic Zephyr; note for mentors: header docs/field access not obvious, and build errors are the only way to learn the layout.
Feeling: confidence 3/5, frustration 3/5.
Result: 21/24; only record-content red, life 3 illegal_i (interrupt). Console dump shows xPSR 0x2100004e: IPSR is IRQ 62 + 16 = 78, my scan rejected IPSR > 63. Removed that bound.
Feeling: confidence 4/5, frustration 1/5.
Result: 24/24, all 11 checks pass (seed 86083354). Done.
Mentor notes: the pure part is clean and idiomatic. The awkward spot is arch_esf: its field layout was not obvious from the public headers (build errors were the only feedback), and on this Zephyr the basic frame is only reachable through the raw struct memory. Also panic has no exception frame at all; return-address builtins happened to give pc/lr inside the caller chain. Real hardware differs: my handler writes the store in ISR context and self-resets; on real flash a torn power loss mid-record could leave partial bytes, and NVIC_SystemReset was permitted here but a real watchdog reset reason/flags would be worth checking. The twin's store write timing (523 us per word, ~5 ms record) and 120-200 ms watchdog are realistic for a sector-level flash model, though real STM32F4 word programming is ~16 us plus erase, not 500 us per word. Students will struggle most with: interrupt-vs-thread context, panic pc/lr without esf, and the ack persistence ordering.
BLOCK DONE

