# Hint ladder: TideMark, level 2

Ten hints, from gentle to specific. The last ones name the function and the mistake but give
no code to paste.

## Hint 1: what the first run shows you
The starter is your level 1 driver. It does not reach the emulation yet, because one function is empty, and after that it stops at once with `FAULT ID`. Read datasheet sections 7, 8 and 10 before you change anything.

## Hint 2: the small pure function first
`tm24_fifo_times` needs only one fact from datasheet section 8: how far apart two samples are. The quick check tests it in a second. Think about which sample `t_wm_ms` belongs to and in which order the array is filled.

## Hint 3: a slow start is normal
After power-on the chip may answer 0xFF for some time, and the time is not the same in every run. Do not wait a fixed time: ask for CHIP_ID again, sleeping between tries, until it answers, and give up only after clearly longer than the datasheet's longest time.

## Hint 4: configure in the chip's order
Continuous mode starts when the CONTROL byte is received and clears the FIFO. Enable the watermark interrupt and install your handler before that, so that the first watermark cannot pass unseen. The oversampling code and the mode share one byte.

## Hint 5: one interrupt, one drain
The helpers disable the interrupt line each time it fires. Your handler reads FIFO_LEVEL, then takes all samples in one read of FIFO_DATA, then calls `tm24_irq_arm`. The command byte and six bytes per sample must fit in your buffers, up to the whole FIFO.

## Hint 6: drain soon, print afterwards
The frame must start within a few milliseconds of the interrupt. Printing is not slow here, but a sleep or a second poll in the handler is: read the FIFO first, then compute and print.

## Hint 7: whose time is it
Records carry no time. The interrupt rises when the fourth sample is appended, and `tm24_irq_time_ms` is that moment. If you find more than four samples, the newest one was completed later than the interrupt, one period for each extra sample. Using the time at which you read is the common mistake.

## Hint 8: a brown-out is silent
A brown-out resets the configuration and stops the conversions; no interrupt tells you. Only the STATUS flag does, so something has to look at it often enough to print the fault line within the limit. Clear the flag, or every look reports the same brown-out again.

## Hint 9: coming back after the fault
In `tm24_run` the usual mistake is to print the fault and stop there. The chip is in standby with an empty FIFO and no interrupt enabled: write the interrupt enable and the CONTROL byte again, and arm the interrupt. The flag that says the chip was powered on is set at boot too, so clear it before you start, or you report a brown-out that never happened.

## Hint 10: the FIFO overrun and the handler
In your interrupt handler the usual mistakes are forgetting `tm24_irq_arm`, which gives exactly one drain and then an overrun, and reading only four samples when the level is five or more, which leaves the rest to the next interrupt until the buffer is full. In `tm24_run` a poll loop that shares the SPI with the handler is safe, but it must not hold a transfer longer than the drain can wait.
