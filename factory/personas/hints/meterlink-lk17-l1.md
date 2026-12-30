# Hint ladder: MeterLink, level 1

## Hint 1: where to start
The silent starter sends nothing: `framing`, `connect` and `reads` are red. Start with `ml_fcs`, `ml_build` and `ml_rx_byte` in `src/ml_frame.c` (R1). `bash firmware/tests/run.sh` turns `host-tests` green before any simulation runs, then work through "Where to start".

## Hint 2: without a connection
`connect` is red, with `sequence` and `idle-end` too: a request after a disconnect draws no `refused`. R3: without a connection an information or ready frame is answered `refused`. R2: answer connect and disconnect with `accepted` and reset both numbers at every connect. Answer only when connected.

## Hint 3: the value of a register
`reads` is red with wrong bytes when a register is read a second time, with `ignores` and `split` too. R4: the answer carries the value read after the request. Call `ml_reg_read` for each whole request instead of reusing an earlier answer.

## Hint 4: the numbers at a connect
`sequence` is red after the second connect, with `reads` and `split` too. R2 and R6: both numbers start at 0 at every connect, even when a connection is still open, and count modulo 8. Reset the send and receive numbers in the connect handler.

## Hint 5: flags inside a frame
`framing` is red on a frame carrying `7E` or `7D`, with `reads` and `ignores` too. R1: between the flags send `7E` as `7D 5E` and `7D` as `7D 5D`, and undo that when receiving. Stuff what `ml_build` writes, and undo it in `ml_rx_byte`.

## Hint 6: frames for others
`ignores` is red (a frame after noise (foreign)), with `reads` and `sequence` too. R7 with R1: a well-formed frame whose address is not yours draws nothing and costs nothing. Compare the frame address with `ml_address()` and drop the frame before acting on it.

## Hint 7: a repeated request
`once` is red (the register was read again for a repeated request), with `sequence` and `reads` too. R14: a request frame received again is not answered again and draws `ready` only, with no new `ml_reg_read`. Compare the frame send number with the one you expect before reading the register.

## Hint 8: a silent reader
`idle-end` is red (the meter sends after the long silence), with `sequence` too. R15: after 2 s without a good frame send nothing more and refuse until a new connect, and survive the short silence. Compare `ml_now_us()` with the last good frame time, and reset on a new connect.
