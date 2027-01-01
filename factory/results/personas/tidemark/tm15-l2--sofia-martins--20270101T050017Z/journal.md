# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md and DATASHEET.md. Some abbreviations are not defined on first use:
SPI only expanded in the intro as "Serial Peripheral Interface" (good); PROM, CRC, FIFO, IRQ
are expanded in problem.md; W1C (STATUS R/W1C) is NOT explained anywhere, I only guessed
"write 1 to clear" from the notation plus the text "write 1 to clear" next to bits. ELF
(Executable and Linkable Format) is given. OSR in the datasheet is never expanded (I read it
as oversampling ratio from the CONTROL table). FIFO_PUSH/POP/watermark appear only in the
glossary/log description.

Equations I write down first (datasheet section 7/8): continuous mode period = 10.0 ms.
The newest sample in a drain completed at t_wm_ms; the previous one completed 10 ms earlier.
So oldest of n samples: out_ms[k] = t_wm_ms - 10*(n-1-k), k=0..n-1.
Example section 8: 1204,1214,1224,1234 at t_wm=1234 -> formula gives same. Good.

Typing: implementing tm24_fifo_times only first (the statement says the host suite is red
until it exists). Then run `check`.

## Block 1, check (~min 3)
Result: `tm24 host suite: all checks passed`. Good, the formula matches the worked FIFO
example and the 16-sample case.

## Block 1, run 1 (~min 6)
Did: nothing else yet, just ran the twin to see the starter as it is.
Expect: build and host tests pass; run A fails at identity because CHIP_ID is read only once
at 4503 us while the chip answers 0xFF until 181000 us (window ~181 ms, fits datasheet "up
to 200 ms").
Result: exactly that. 6/23 points. Report also says BROWNOUT at 21392648 us (about 21.39 s),
run B reached 2 s. It says "data within 100 ms of it" for boot-retry, so the clock starts when
CHIP_ID answers 0x24.
Feeling: confidence 3/5 (the maths part was fine), frustration 2/5 (a lot of wording, W1C and
OSR still unexplained).
Next: rewrite the driver init: poll CHIP_ID, clear POR_SEEN, enable watermark IRQ, start
continuous mode OS16. Then the IRQ handler and main loop.

## Block 1, edit (~min 12)
Typing the CHIP_ID poll loop (sleep 5 ms between reads, give up after 500 ms since the
datasheet says 0xFF lasts up to 200 ms) and the configuration writes after a good PROM:
clear POR_SEEN (so the power-on flag is not mistaken for the brown-out later), INT_ENABLE
bit1=1, CONTROL = OS16 (4)<<2 | continuous (2) = 0x12. Still leaving the old single-shot loop
for the next block.
Typing-left: 17 lines of 60 this block. Close-enough 20 minutes; the driver loop and IRQ
handler are still to write, I will do those next block.

BLOCK DONE

## Block 2, edit (~min 22)
Wrote the watermark handler and the main loop.
Design (sections 7, 8, 10): on IRQ read FIFO_LEVEL (1 byte), then one FIFO_DATA frame of
6*n bytes (n<=16, max 97 bytes with command). Completion time of newest of n samples is
t_irq + 10*(n-4) (4 samples at the watermark instant; an extra n-4 arrive 10 ms apart), then
tm24_fifo_times gives all T. Compensate immediately, queue the lines, re-arm the line.
Main loop wakes every 5 ms, reads STATUS:
- POR_SEEN -> clear it, print FAULT POR, rewrite INT_ENABLE=0x02 and CONTROL=0x12, re-arm;
- FIFO_OVERRUN -> clear it too;
- print every queued sample line.
Clearing POR_SEEN right after the good PROM should avoid a false FAULT POR at power-on.
Expect: identity/prom-crc/fifo-config/fifo-drain/fifo-overrun/fifo-samples/boot-retry go green;
por-recovery hopefully too. Not sure whether the grader expects FAULT POR at power-on too.
Typing-left: 51 lines of 60, block costs 34 minutes. Ran `check`: all host checks passed.

## Block 2, run 2 (~min 28)
Did: ran the twin.
Expect: most checks pass; watch T accuracy and the brown-out timing.
Result: 23/23, all 14 checks pass. Identity got 0x24 at 124102 us after 25 retries;
PROM ok; 746 watermark drains, worst IRQ->frame 3 us; max FIFO level 4; 2984 lines,
worst T error 902 us; FAULT POR 3908 us after brown-out, first FIFO_PUSH 9707 us after;
first data line 42102 us after window end. Nothing broken.
Feeling: confidence 5/5, relief 4/5. I am not completely sure why T error was 0.9 ms
maybe the tick truncation at 0.5 ms, but it is inside 1.5 ms.
Next: session passed, write feedback.

BLOCK DONE

