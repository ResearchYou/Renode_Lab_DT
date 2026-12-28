# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first (source: firmware/src/*.c, include/watch.h), then skimmed problem.md (source: problem.md). Looks like a classic crash-log over reset: pure ring/CRC functions plus a fatal handler. Straightforward. Wrote both files in one go: CRC-32/CRC-8, record build/validate, newest/next slot, boot frame, boot path with ack word in store words 64/65, fatal handler turns pump off first, writes the slot, idles.

Ran `check`: 22 of 22 host cases PASS. Good, pure stuff is done.
Expect: twin should build; records and boot frames maybe fine, panic pc/lr might be a problem if esf is NULL.
Feeling: confidence 4/5, annoyance 2/5 - Zephyr devicetree/Kconfig stuff is unfamiliar, and the typing budget already says 134 lines -> 38.3 min for this block, which is ridiculous for this much code.
Next: run the twin and look at the checks.

## Block 1, first twin run
Result: build PASS, host 61/61 PASS, run-completes PASS, most checks PASS, only record-content FAIL: life 3 illegal_t job 0 instead of 2. Bug: I set f.job=sw_job_current() only in the panic branch, forgot the illegal-in-thread case (I had set it right for panic because esf gave pc/lr anyway).
Feeling: confidence 4/5, annoyed 2/5 - obvious copy/paste omission, and the Zephyr panic ESF actually had pc/lr (80... inside sw_panic_here, lr in sw_panic_call) so no unwinding tricks needed. The Renode run is fast at least.

## Block 1, second twin run
Fix: set f.job = f.context ? 0 : sw_job_current() after decoding esf, for all kinds.
Result: 24/24 points, all 11 checks PASS, verdict pass (seed 739567640). Earlier run had a different seed and also passed everything except the job field; fixed and nothing broken.
Feeling: confidence 5/5, satisfied. This was easy for someone who has done STM32 fault dumps; the main friction was the Zephyr naming and the weird typing-time accounting. Overall the lab is clean and the bench log is good for debugging.

BLOCK DONE

