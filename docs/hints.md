# Level 1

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

# Level 2

## Hint 1: where to start
The silent firmware leaves every run check red, including `framing`, `reads` and `long`. Start with `ml_may_send` and `ml_acked` in `src/ml_frame.c`, the R9 and R10 pure functions. `LEVEL=2 bash firmware/tests/run.sh` turns `host-tests` green before Renode runs.

## Hint 2: the arithmetic of the window
`window-used` is red at the wrap from 7 to 0. R9 and R10 need `ml_may_send` and `ml_acked` to count the frame difference modulo 8, not on the raw numbers.

## Hint 3: the announced maximum
`frame-size` is red with fields of 64 bytes when a smaller maximum was announced. R8: no information field may be longer than the maximum announced in the connect, and fields of 16 bytes or more are expected. Save the maximum from the connect and cut each chunk to it.

## Hint 4: the announced window
`window-used` is red with too few frames in flight after a request. R10: the window is a duty as well as a limit. Send as much as the window allows as soon as it opens.

## Hint 5: not ready
`not-ready` is red with information while the reader is not ready. R11: after `not ready` send no information until `ready`. R12: on that `ready` send again at once everything from its `R`, then go on. Keep track of whether the reader is not ready.

## Hint 6: the timer
`retransmit` is red with frames sent again at the wrong gap: the timer is not restarted by a send or an acknowledgement. R13: restart it on both, stop it while the reader is not ready, and repeat all unacknowledged frames in order from the oldest, the last within 25 ms of the first.

## Hint 7: a repeated request
`once` is red because the register was read again for a repeated request, with `sequence` too. R14: a request frame received again is not answered again and gets `ready` only, with no new `ml_reg_read`. Check the frame send number against the one you expect before answering.

## Hint 8: a silent reader
`idle-end` is red because the meter sends too long after the reader's last frame, with `sequence` too. R15: after 2 s without a good frame end the association, send nothing more and refuse until a new connect, and stay silent by 2.8 s. Survive the short silence.