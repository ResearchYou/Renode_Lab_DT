# Journal of Ioana Popescu

## Block 1, before run 1 (~min 10)
Read problem.md top to bottom, then section 3 and the starter notch. I copied the 50 Hz notch and gave the state arrays of 3 so all three notches run one after another (source: problem.md section 3 and starter notch.c). I kept the same Q30 coefficients and GUARD bits as the starter.
Expect: native tests pass for the notch; gain tests and cabinet checks still fail.
Feeling: confidence 3/5, slight anxiety about 64-bit overflow and the 8 ms deadline.
Next: run-twin to see the compiler and tests.

## Block 1, after run 1 (~min 16)
Result: build PASS and trusted-inputs PASS. The host suite has 106 of 117 cases right, and every failure is about gain (gain-ramp-block-1..4 and gain-limits-block-1). So the three notches are fine, the gain is still only the starter's limit.
Feeling: confidence 4/5, relieved the notches work first try, a bit annoyed I still have the whole gain and power cut.
Next: write gain_reset/gain_block with the ramp and limit after the gain.

## Block 2, before run 2 (~min 27)
Doing: replaced the TODO in gain.c. I keep current gain in struct gain (q12), compute num = old*128 + (target-old)*(i+1), multiply sample by num, divide by 128*4096 with rounding, then limit once after the gain (source: problem.md section 4). For negatives I subtract the half before dividing so rounding is symmetric.
Expect: host gain tests pass now; the cabinet checks may still fail for gain-ramp and power cut because engine.c still passes 4096 and ignores CODEC_LOST.
Feeling: confidence 3/5, I had to think about how many bits the product needs.
Next: run-twin.

## Block 2, after run 2 (~min 35)
Result: host tests all pass now (117 of 117). Build, trusted-inputs and simulation pass; whine, hum and silence pass. Still red: stream-order at 8.338 s, filter-accuracy in quiet announcement (expected 2709 got 5419, like double), loud-passage (expected -16082 got -32165, wrapped/limited wrong), gain-ramp, clock-loss. I understand: engine.c still passes 4096 instead of codec_gain(), and never handles CODEC_LOST, so all the remaining failures are in engine.c (source: report hints and starter engine.c TODO).
Feeling: confidence 3/5. The host part is done; the engine/power-cut race is the scary part.
Next: engine.c — take the gain of the filled half from codec_gain() and handle LOST by zeroing tx.

## Block 3, before run 3 (~min 48)
Doing: in codec_isr I now read codec_gain() together with status, and handle CODEC_LOST by setting a lost flag. In engine_work, if lost I zero all 256 samples of tx and reset the filters, without codec_done. I compute the half into a separate result array, then under irq_lock check lost again and only then copy to tx and call codec_done, so tx is not left half-written by a power cut (source: problem.md sections 2 and 4 and report hints).
Expect: gain-ramp, loud-passage, stream-order and filter-accuracy should get better; clock-loss should pass if tx is zeroed in time.
Feeling: confidence 2/5, the race between the interrupt and engine_work makes me nervous.
Next: run-twin.

## Block 3, after run 3 (~min 77)
Result: everything is green! 117/117 host tests, and all 13 cabinet checks: stream-order, block-deadline (slowest 3.9 ms), filter-accuracy (-92.5 dBFS), whine, hum, silence, loud-passage, gain-ramp (-90.6 dBFS) and clock-loss (2 power cuts, no old sample). The typing this block was 46 lines, over my 25-line pace, so the block cost 36.8 minutes, but I finished in the same block.
Feeling: confidence 5/5, very relieved; the race with irq_lock worked first try. A bit tired because the engine rewrite took many lines.
Next: nothing, task passed at minute ~77.

BLOCK DONE

