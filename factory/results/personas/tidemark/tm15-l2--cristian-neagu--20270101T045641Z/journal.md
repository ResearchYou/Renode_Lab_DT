# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem.md and DATASHEET.md. The FIFO sample math is obvious: 100 Hz means 10 ms between samples, so oldest is `t_wm_ms - 10*(n-1)`. Filled in `tm24_fifo_times` (source: problem.md "Frame format"/datasheet section 8).
Expect: host suite green, then emulation hits the slow start and prints FAULT ID.
Feeling: confidence 3/5, energy 3/5, 2 a.m. pizza brain.
Next: run-twin to see what the report says.

## Block 1, run 1 (~min 20)
Did: implemented `tm24_fifo_times`, ran twin.
Result: host suite 40/40 green, build green, reset-timing green. Fails at CHIP_ID (frame 2 got 0xff), so PROM/config/FIFO/POR checks never run. Report says boot window ended at 32000 us in run A (seed-specific), starter only asks once at 4503 us.
Feeling: confidence 3/5, mild annoyance that one early fail hides every other check. Anyway, checks are all red mostly because it stopped early.
Next: retry CHIP_ID until 0x24, then set up continuous mode + FIFO + IRQ + POR recovery.

## Block 2, run 2 (~min 20)
Changed: CHIP_ID now retried every 1 ms until 0x24 (source: problem.md R13 / datasheet 10). PROM check kept as is. Clear the initial STATUS POR flag silently, then install IRQ handler, write CONTROL continuous OS16 (0x12), write INT_ENABLE=0x02, arm. Handler reads FIFO_LEVEL, drains it in one FIFO_DATA frame, computes sample times with tm24_fifo_times anchored at tm24_irq_time_ms() + 10*(level-4), compensates and prints, then re-arms. Main loop sleeps 5 ms and polls STATUS for POR_SEEN; on brown-out prints FAULT POR, clears bit, reconfigures and re-arms.
Expect: identity/PROM/config/fifo-samples pass or first FIFO check tells me what latency/format is off; POR should recover.
Feeling: confidence 3/5, a bit worried about the 5 ms drain deadline and workqueue latency.

## Block 2, run 2 result (~min 41)
Result: 23/23, all 14 checks green. Worst T error 802 us, drain latency 3 us, POR line 2.7 ms after brownout, boot retry 36.8 ms after window.
Feeling: great, confidence 5/5, tired 4/5. Surprisingly clean for a 2 a.m. hackathon run; mostly because I copied the starter frame helpers and just added the handler.
BLOCK DONE
BLOCK DONE