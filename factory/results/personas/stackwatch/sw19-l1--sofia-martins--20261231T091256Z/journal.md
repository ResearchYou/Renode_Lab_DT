# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Write down what I understand in equations before coding:
- Record words w0..w8: magic 0x53574154, seq (1,2,...), kind (1 illegal, 2 panic), pc, lr, context (0 thread/1 interrupt), job (1..3, 0 in interrupt), code (panic code else 0), check = CRC-32 IEEE over words 0..7.
- Valid = magic correct AND check correct.
- Boot frame 39 bytes: 0x5A, flag 1/0, 36 bytes little-endian of newest valid record words 0..8 (or zero), last byte CRC-8 poly 0x07 init 0 no reflection no xor over first 38 bytes.
- sw_newest: slot of valid record with highest seq, -1 if none.
- sw_next_slot: free/invalid slot first (lowest index), else slot of oldest valid record (smallest seq). Examples agree: [5,6,3,4] -> oldest is slot 2 (number 3); slot 2 torn -> invalid slot 2.

Abbreviations I had to check in the statement: CRC (cyclic redundancy check, given formula), pc/lr (program counter/link register, stacked), IEEE, ISR. "SOF" = start of frame (0x5A). Some are not defined on first read, but the table of record fields and the worked examples clarify them.

Next: implement the pure functions in watch_pure.c and run the host tests with check.

## Block 1, after check (~min 31)
Doing: wrote the pure functions (CRC via crc32_ieee, record build/valid, newest/next slot, boot frame with hand-written CRC-8 poly 0x07).
Result: 22 of 22 host cases PASS on the first try. Typing was 47 lines, so the tool says this block costs 31.3 min (over the 30-line pace).
Feeling: confidence 5/5, frustration 1/5. The example table matched my equations exactly.
Next: write watch.c boot path and fatal handler. I have only 13 typed lines left in this block's allowance, so I will stop here.
BLOCK DONE

## Block 2, start (~min 31)
Plan for watch.c:
- Boot: read ring 0..35, newest = sw_newest. Read stored ack (words 64..66 with magic 0x41434B31 and CRC) -> acked seq (0 if invalid). Send boot frame (newest or NULL). Pending if newest valid seq > acked. Register on_ack; pump on iff no pending.
- Ack ISR: persist acked seq (write 64 magic, 65 seq, 66 CRC first), then pump on unless a fault already happened in this life.
- Fatal hook: pump off first, context from stacked xPSR IPSR (0 thread, nonzero interrupt), job = 0 in interrupt else sw_job_current(), kind = panic if reason K_ERR_KERNEL_PANIC else illegal, code = sw_panic_code() for panic. Read ring, seq = newest+1, slot = sw_next_slot, build record, write 9 words.
- For panic esf may be NULL; I guess Zephyr passes NULL from k_panic, so I use __builtin_return_address(0/1) as a first try.

Expect: build may fail on struct arch_esf field names; if it builds, run-twin will show which checks pass.
Typing this block: my compact watch.c should be about 56 new lines (under 60).
Result: build OK, 61/61 host cases, 11/11 checks PASS, 24/24 on seed 724502659. Panic pc=08003114 lr=080004df inside the bench's ranges; illegal thread and interrupt cases also matched.
Reviewing my code: I set ack_seq=seq in the fatal hook, so if an ACK arrives after a new crash in the same life it would wrongly mark the new record acknowledged. I removed that line so the ACK only persists the sequence that was pending at boot.
Expect: same 24/24 on another seed.
Feeling: confidence 5/5, surprised it worked first time; a bit worried about the rare ACK-after-crash timing, which I just fixed.

## Block 2, after second run (~min 65)
Result: seed 288517268 also gives 11/11 checks, 24/24 points. The fix for the ACK-after-crash case kept everything green.
Feeling: confidence 5/5, relief 4/5. The lab passed.
Next: if the session is over, write feedback.json as the harness asks.
BLOCK DONE