# Journal of Darius Stan

## Block 1 (min 0-30)
Skimmed the examples table, ignored most of the text. Wrote the pure functions: crc32_ieee over words, record build, valid check, newest, next slot, crc8 poly 0x07, boot frame.
Ran check: 22 of 22 PASS first try. Feeling: confidence 4/5, happy, Python brain handles this fine. C is weird but the examples are clear.
Next: the hardware part in watch.c, that looks scary with registers and interrupts.
BLOCK DONE

## Block 2 (min 30-70)
Wrote watch.c: boot reads ring, sends frame, pump off until ack if record not acknowledged (ack word 64), fatal handler pump off first then writes record to next slot with seq+1.
Hit the typing limit by writing too much at once (45 lines), had to delete stuff to get back to 40. Took hint 1, it just said run tests first which I already did.
Problem: I had to cut f.pc, f.lr, f.code lines to fit, so record content is incomplete. Will add them back next block.
Feeling: confidence 2/5, frustrated with the line limit. Next: add pc/lr/code and run the twin.

## Block 3, run 1 (~min 72)
Doing: added f.pc, f.lr, f.code back into fatal handler. First time building the hardware part.
Expect: compile maybe errors; if it runs some checks green.
Result: build failed: crc8 name conflicts with zephyr header. Renamed my_crc8.
Feeling: confidence 2/5, classic name clash, easy fix. Next: run again.

## Block 3, run 2 (~min 76)
Doing: renamed crc8 to my_crc8.
Expect: build passes, maybe some hardware checks fail.
Result: 24/24 PASS, all 11 checks green on seed 427411460. Done!
Feeling: confidence 5/5, surprised it worked first hardware try. The examples and the pump-first nudge in the statement were enough. Too much text in the problem though, I mostly used the examples table.
BLOCK DONE

