# Journal of Ioana Popescu

## Block 1 (~min 0)
Doing: read problem.md from top to bottom. Wrote watch_pure.c: CRC-32 over words using crc32_ieee, record build (magic, seq, kind, pc, lr, context, job, code, check), validity, newest/next slot, and boot frame with CRC-8 poly 0x07.
I tried crc8_ccitt(0, f, 38) first (source: watch.h includes zephyr/sys/crc.h and I assumed Zephyr has it), but the host compile said implicit declaration and undefined reference.
Result: wrote my own CRC-8 loop instead. check: 22 of 22 cases right. Pure functions green!
Feeling: confidence 4/5, relief. A bit worried I typed 47 lines in one block by accident and it cost 37.6 minutes already.
Next: write watch.c: boot report once at every boot, pump hold until ack if an unacknowledged record exists, record in fatal hook.

BLOCK DONE

## Block 2 (~min 38)
Doing: wrote watch.c. At boot: read the four slots, find newest valid, send the 39-byte frame, and if the newest record's sequence is not equal to the ack word 64 keep the pump off and register an ack callback that turns it on and writes word 64. In the fatal hook: pump off first, read ring, next seq and slot, fill fault (kind panic if K_ERR_KERNEL_PANIC else illegal, pc/lr/xpsr context from esf, job from sw_job_current), write the nine words, idle.
Issue: typed 58 lines first (over 50 allowance), then still 53 after edits. Had to compact the file to 44 lines before run-twin would start.
Result: run-twin at seed 1170756109: PASS everything, 24/24, 11/11 checks, host 61/61. First run!
Feeling: confidence 5/5, very relieved. Slightly annoyed the typing allowance counted lines even after deleting comments, but compacting worked.
Next: session passed, done.

BLOCK DONE

