# Hint ladder: TideMark, level 1

Ten hints, from gentle to specific. The last ones name the function and the mistake but give
no code to paste.

## Hint 1: read before you write
Read the datasheet sections 2, 3, 4 and 10 once, then the requirements table of the statement. Note on paper which frame each requirement is about: what you send, what comes back, and what has to pass before the next one. Most failures at this level are about order and time, not arithmetic.

## Hint 2: start with the two pure functions
The quick check, `bash /workspace/firmware/tests/run.sh`, runs in a second and needs no chip. Write `tm24_prom_crc` against the worked example of datasheet section 6, then `tm24_compensate` against section 9. The worked example gives every intermediate value, so you can print yours and compare.

## Hint 3: the first frame and its answer
One command byte, then one byte per data byte, all in one call of `tm24_spi_xfer`. The byte that comes back while you send the command is not data, so the answer starts at the second byte of `rx`. Bit 7 of the command says read or write. Check your first read of CHIP_ID in the chip log.

## Hint 4: the chip is deaf for a while after a reset
The datasheet gives a quiet time after the soft reset. A frame that starts inside it is ignored in full, and you read 0xFF. Sleeps are rounded up to the system tick; a sleep a little longer than the quiet time is the safe side. The chip log has `IGNORED_FRAME` lines that say how much time was still left.

## Hint 5: a calibration you can trust
The PROM is 24 bytes and must come out in one frame. The CRC covers the first 22 bytes, including the two reserved ones, and the stored value is big-endian in the last two. The ten calibration words are signed: a word with its top bit set is negative.

## Hint 6: a conversion takes time
A raw register read while the chip is converting returns the previous sample, without any error. Table 3 of datasheet section 3 gives the time for each oversampling code. Start one conversion at a time, wait at least that long, then read.

## Hint 7: one sample, one frame
The chip latches pressure and temperature together at the first raw byte of a frame and releases them when CS rises. Two frames for one sample can give you the pressure of one moment and the temperature of another, which the value check sees as a wrong line.

## Hint 8: a period that does not drift
If you sleep a fixed time after your work, the time of the work and of the conversion is added to every period and the lines drift apart. Sleep until an absolute uptime that you advance by the period. Take the `T` of a line from the clock at the moment you read the sample, not at the moment you start the conversion.

## Hint 9: the usual mistakes in the value functions
In `tm24_compensate` the common mistake is to multiply two 32-bit values and shift afterwards: several products do not fit in 32 bits, so do the whole formula in a wider signed type. The raw values arrive as 24 bits, so a negative one must be sign-extended before it reaches the function. Shifts of negative numbers must round toward minus infinity. In `tm24_prom_crc` the common mistake is the wrong start value or a bit order.

## Hint 10: what `tm24_run` must do around a bad part
In `tm24_run` a driver usually fails the rejected part by going on after the CRC mismatch: after printing the fault line it must write no configuration register and print no data line. The other usual mistake is to check the CRC only on a part that the quick check happens to use, so compare what the chip log shows against section 6 byte for byte.
