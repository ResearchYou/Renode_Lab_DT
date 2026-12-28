# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and DATASHEET.md. Notes:
- Continuous mode: 100 Hz period = 10.0 ms; first completion after conversion time 5.8 ms at OS=16. Sample completions are 10 ms apart. Watermark IRQ at 4 samples.
- For `tm24_fifo_times(t_wm_ms, n, out)`: newest sample is at t_wm_ms, older ones every 10 ms:
  out[k] = t_wm_ms - 10*(n - 1 - k), for k=0..n-1. (datasheet section 8 example: 1204,1214,1224,1234)
- Terms I had to guess: "W1C" in the STATUS table is not spelled out; from the problem glossary (STATUS_CLEAR, "write 1 to clear a flag") I assume W1C means write 1 to clear. "OSR" is not expanded either, but table gives codes 0..6.
- Plan: do the small pure function first (hint topic doesn't count, I just see the table says it's first in the host suite), check it, then the driver.

Doing: implementing tm24_fifo_times with the formula above.
Expect: host suite passes fifo_times checks; rest already worked.
Result: `check` passed: "tm24 host suite: all checks passed". Good.
Next: also changed the CHIP_ID read into a retry loop (read every 5 ms, give up with FAULT ID after 1000 ms; datasheet says up to 200 ms of 0xFF). I have not run the twin yet because the driver still uses single-shot mode.
Feeling: confidence 3/5 (math part easy, the interrupt/brown-out plumbing still to write), frustration 1/5.

BLOCK DONE

## Block 2, start (~min 20)
Equations for the FIFO interrupt handler:
- INT rises when the 4th sample is appended, at time t_wm. `tm24_irq_time_ms()` gives that time in ms.
- If the FIFO holds n>4 samples when I read FIFO_LEVEL, the extra n-4 samples were appended 10 ms apart after INT rose, so the newest is at t_wm + 10*(n-4). Then `tm24_fifo_times(t_newest, n, times)` gives all T values (datasheet section 8 example).
- I must read FIFO_DATA in ONE frame of 6*n bytes (command 0x85 then zeros; address stays at FIFO_DATA). Drain must start <=5 ms after IRQ (problem R9). I read FIFO_LEVEL first, then drain, then arm the IRQ, then print (printing takes time on the UART, so drain before printing).
Doing: adding the handler + global calibration array; installing handler. Not configuring continuous mode yet.
Expect: compiles and host suite still passes.
Result: check passed, all host checks green. The handler is installed but the driver still runs the old single-shot loop, so I have not run the twin.
Feeling: confidence 3/5, frustration 2/5 (I am unsure about the exact ordering the grader wants for the configuration writes).
Next: replace the single-shot loop with continuous mode at 100 Hz, OSR 16, watermark interrupt enabled, clear the power-on POR flag silently, and poll STATUS for brown-outs.

## Block 3, before run (~min 50)
Doing: replaced single-shot loop with CONTROL=(OS16<<2)|MODE_CONTINUOUS (0x12), INT_ENABLE=0x02, STATUS=0x10 to clear the power-on POR_SEEN (datasheet section 10 says POR_SEEN is set at power-on too, so I clear it silently once; a later brown-out sets it again and I print FAULT POR, clear it, and rewrite INT_ENABLE and CONTROL). Main loop polls STATUS every 5 ms and clears FIFO_OVERRUN if set.
Expect: build, host-tests, reset/identity/prom/protocol/fifo-config/fifo-drain/fifo-overrun/fifo-samples/por-recovery/boot-retry should pass. Unsure: whether writing STATUS before configuration is judged as a "configuration register" (should be fine on good PROM), and whether my 1000 ms ID timeout prints FAULT ID only if never 0x24.
Feeling: confidence 3/5, frustration 2/5.
Running: run-twin.
Result: ALL CHECKS PASSED, 23/23 points, 14/14 checks. Worst T error 803 us <= 1500 us; brown-out reported 4083 us after (limit 50000); first data line 39806 us after boot window end (limit 100000); max FIFO level 4, no overrun; 2992 lines match FIFO_POP in order.
Feeling: confidence 5/5, relief and happiness 5/5. I am surprised it passed on the first full run; the equations and the "drain then print" order worked.
Next: done; write feedback if asked.

BLOCK DONE