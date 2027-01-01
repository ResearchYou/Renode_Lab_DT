# Journal of Cristian Neagu

## Block 1, run 1 (~min 3)
Skimmed problem.md and the datasheet (source: problem.md section 1 and DATASHEET.md sections 7-8). The starter only has `tm24_fifo_times` empty; the old driver is a level 1 single-shot loop. Filled in `tm24_fifo_times` with the 10 ms spacing: newest is `t_wm_ms`, each older one 10 ms earlier. That matches the worked example 1204..1234.
Expect: host suite goes green, then emulation probably fails on identity because starter only reads CHIP_ID once (problem.md says the chip answers 0xFF while starting).
Feeling: confidence 4/5, energy 4/5. Let's hit Run and see what the report says.

## Block 1, run 1 result (~min 18)
Result: host tests green (40/40), build and trusted-inputs green, soft reset green. Identity red: CHIP_ID at 4503 us returned 0xFF, chip boot window ends at 156000 us. Everything else red because it stops there. Report also tells me the brown-out in run A is at 18210058 us (source: run 1 report).
Feeling: confidence 3/5, frustration 2/5, it's 2 a.m. but the report is readable. Next: rewrite tm24_run: retry CHIP_ID until 0x24, then PROM, then continuous mode at OS16 with watermark IRQ, drain in handler, handle POR.
BLOCK DONE

## Block 2, run 2 (~min 28)
Doing: rewrote tm24_run. Retry CHIP_ID every 5 ms until 0x24 (source: problem.md R13 and run 1 report boot window ended at 156000 us), then one 25-byte PROM frame and CRC check, clear POR_SEEN silently at startup, install IRQ handler, arm, enable watermark interrupt (INT_ENABLE bit 1 = 0x02) then continuous mode OS16 (CONTROL = 0x12) (source: DATASHEET.md sections 4, 7, 8; problem.md helper table for tm24_irq_*). Handler reads FIFO_LEVEL, drains that many samples in one FIFO_DATA frame, computes times from irq time + 10*(n-4), prints, rearms. Main loop just sleeps 2 ms for now; haven't added brown-out polling yet.
Expect: identity, prom-crc, fifo-config, fifo-drain, fifo-overrun, fifo-samples and boot-retry go green; por-recovery still red.
Feeling: confidence 3/5, focused. The interrupt/workqueue thing is new to me but the helper API is clear enough.

## Block 2, run 2 result (~min 41)
Result: 20/23, 13/14 checks green! identity, prom-crc, fifo-config, fifo-drain, fifo-overrun, fifo-samples (worst T error 302 us), boot-retry all green (1424 samples, 356 drains, max FIFO level 4). Only por-recovery red: no FAULT POR line. Brown-out at 14333733 us this seed (source: report).
Feeling: confidence 4/5, excited, nearly done. Next: poll STATUS in the main loop for POR_SEEN, print FAULT POR once, clear bit 4, re-enable watermark interrupt and continuous mode.
BLOCK DONE

## Block 3, run 3 (~min 43)
Doing: added 5 ms STATUS poll in main loop; on POR_SEEN print FAULT POR, clear STATUS bit4, rewrite INT_ENABLE=0x02 and CONTROL=0x12 and rearm IRQ. Startup clear already silent so no startup FAULT POR (source: problem.md R11, DATASHEET.md section 10).
Expect: por-recovery green, 23/23.
Feeling: confidence 4/5, tired but this should be the last one.

## Block 3, run 3 result (~min 67)
Result: 23/23, 14/14 checks pass. FAULT POR 1097 us after BROWNOUT, first new FIFO_PUSH 6895 us after, STATUS_CLEAR por=1. All done. That report diff ("1 fixed, 0 broken") is nice and quick to scan, which is what I wanted at 2 a.m.
Feeling: confidence 5/5, happy, going for pizza. Main annoyance was the 50s wait per full run and the big chip log making my head hurt; would love a quicker check for the emulation-only checks.
BLOCK DONE