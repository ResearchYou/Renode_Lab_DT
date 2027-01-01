# Journal of Ioana Popescu

## Block 1, before run 1 (~min 8)
Read the problem statement top to bottom and the datasheet sections 7, 8 for the FIFO times. The formula came from the datasheet example: newest sample is at t_wm_ms, each older one is 10 ms earlier. I wrote that loop in tm24_fifo_times (source: DATASHEET.md section 8 example). The rest of tm24_run still does the level 1 single-shot polling; I want to check the host test passes first.
Expect: host check says all checks passed.
Result: check passed, all checks passed. Good, the fifo formula seems right.
Next: run the twin to see what the grader says about the driver.

## Block 1, run 1 (~min 10)
Doing: no driver changes yet, still the starter single-shot loop. Running the twin.
Expect: the problem statement says it prints FAULT ID and stops because the chip is slow to start.
Result: 6/23 points. Everything after identity was "not judged" because CHIP_ID at frame 2 returned 0xff. The report says the boot window ends at 75000 us and the other failures say no CONT_START, no FIFO_READ_FRAME, no FAULT POR. Reset timing and protocol pass.
Feeling: confidence 2/5, frustrated ("of course it stops at the first thing"). The problem statement already warned about this.
Next: keep asking CHIP_ID in a loop until it reads 0x24, sleeping a few ms between tries, before reading the PROM.

## Block 1, run 2 (~min 17)
Doing: wrapped the CHIP_ID read in a retry loop with a 5 ms sleep until id == 0x24 (source: DATASHEET.md section 10, problem.md R13).
Expect: identity passes and the PROM is read; then it stops at the level 1 single-shot loop with fifo checks failing.
Result: 11/23 points. identity, prom-crc and boot-retry now pass; it returned to the old single-shot loop (300 data lines but no FIFO_POP). Remaining: fifo-config, fifo-drain, fifo-overrun, fifo-samples, por-recovery.
Feeling: confidence 3/5, relieved but the FIFO/IRQ part looks big. I have not used volatile or interrupts before.
Next: re-read datasheet sections 7 and 8, then write continuous mode + watermark interrupt + drain and POR handling. Probably next block.

BLOCK DONE

## Block 2, run 3 (~min 20)
Read datasheet sections 7, 8, 10 again and asked hint 5 (one interrupt, one drain: read FIFO_LEVEL, read all samples in one FIFO_DATA frame, then tm24_irq_arm).
Doing: replaced single-shot loop with continuous mode OS16 (CONTROL=0x12), enabled watermark IRQ (INT_ENABLE=0x02), installed handler that drains FIFO in one frame and computes sample times with tm24_fifo_times(irq_time + 10*(n-4)), prints after draining. Also clears POR_SEEN at power-on silently, and main loop polls STATUS every 5 ms to detect brown-out, prints FAULT POR, clears the bit and reconfigures.
Expect: fifo-config, fifo-drain, fifo-overrun, fifo-samples and por-recovery should mostly pass; watch for timing or time formula mistakes.
Feeling: confidence 2/5, I typed a lot (46 lines) and it felt fast; worried about the brown-out timing and whether T is right.

## Block 2, after run 3
Result: 23/23 points, all 14 checks pass! Continuous mode 0x12 and INT_ENABLE 0x02 passed fifo-config; 747 drains all paired with IRQ and worst start 3 us after IRQ; max FIFO level 4; all 2988 sample lines match FIFO_POP, worst T error 653 us; FAULT POR 4.1 ms after brownout and sampling resumed 9.9 ms after; boot retry fine.
Feeling: confidence 5/5, really happy and a bit surprised it worked on the first full try. I typed 46 lines and the block cost 36.8 minutes because I went over the 25-line pace, but it passed. The hint about reading FIFO_LEVEL then draining all in one frame before re-arming was the key.
Next: done, write feedback.

BLOCK DONE

