# Level 1

## Hint 1: where to start
The silent starter sends nothing, so `framing`, `connect`, `reads`, `split`, `sequence` and `ignores` are red while `run-completes` stays green. Start with `ml_fcs`, `ml_build` and `ml_rx_byte` in `src/ml_frame.c`, the R1 codec. `bash firmware/tests/run.sh` turns `host-tests` green before any simulation runs.

## Hint 2: the check value
`host-tests` is red (the `ml_fcs` case), so the simulation does not run. With that mistake run anyway, `framing`, `connect`, `reads`, `split`, `sequence` and `ignores` are red while `run-completes` stays green. R1: CRC-16/X-25 starts at `0xFFFF`, not 0, ends with XOR `0xFFFF`, and `123456789` gives `906E`.

## Hint 3: without a connection
`connect` is red (no refusal after a disconnect) and `sequence` too, while `framing`, `reads`, `split` and `ignores` stay green. R3: without a connection an information or ready frame is answered `refused`. R2: connect and disconnect are answered `accepted`, the connect carrying its two bytes.

## Hint 4: the value of a register
`reads` is red with wrong bytes when a register is read a second time, and `split` and `ignores` too, while `framing`, `connect` and `sequence` stay green. R4: the answer carries the value read after the request. Call `ml_reg_read` for each whole request instead of reusing an earlier answer.

## Hint 5: half a request
Only `split` is red: the first frame of a two-frame request gets no `ready` within 100 ms, while `framing`, `connect`, `reads`, `sequence` and `ignores` stay green. R5: acknowledge each request frame with `ready` and answer only when the message is whole. Reassemble the fields instead of treating a part as a request.

## Hint 6: the numbers at a connect
`sequence` is red after the second connect (`N(R)` goes on from the first connection), and `reads` and `split` too, while `framing`, `connect` and `ignores` stay green. R2 and R6: both numbers start at 0 at every connect and count modulo 8. Reset the send and receive numbers in the connect handler.

## Hint 7: flags inside a frame
`framing` is red (`bad check or escape`) on a frame carrying `7E` or `7D`, and `reads`, `split`, `sequence` and `ignores` too, while `connect` stays green. R1: between the flags send `7E` as `7D 5E` and `7D` as `7D 5D`, and undo that when receiving.

## Hint 8: frames for others
`ignores` is red (`a frame after noise (foreign)`) and `reads`, `split` and `sequence` too, while `framing` and `connect` stay green. R7 with R1: a well-formed frame whose address is not yours draws nothing and costs nothing. Compare the address byte with `ml_address()` and drop the frame.

# Level 2

## Hint 1: where to start
The silent firmware leaves every run check red and `run-completes` green. Start with `ml_may_send` and `ml_acked` in `src/ml_frame.c`, the R9 and R10 pure functions. `LEVEL=2 bash firmware/tests/run.sh` turns `host-tests` green before Renode runs.

## Hint 2: the arithmetic of the window
`host-tests` is red, so the run does not start. With `ml_may_send` wrong at the wrap from 7 to 0, only `window-used` is red and `window-limit` stays green. R9 and R10 need `ml_may_send` and `ml_acked` to count the frame difference modulo 8, not on the raw numbers.

## Hint 3: the announced maximum
`frame-size` is red (fields of 64 bytes when a smaller maximum was announced) while `long` and every other check stay green. R8: no information field may be longer than the maximum announced in the connect, and use at least 16 bytes or all that is left. Save the maximum from the connect and cut each chunk to it.

## Hint 4: the announced window
`window-used` is red (too few frames in flight) and `window-limit` stays green: after a request the meter sends one frame and waits for its acknowledgement while more is left. R10: the window is a duty as well as a limit. Send as much as the window allows as soon as it opens.

## Hint 5: not ready
`not-ready` is red (information while the reader is not ready) and every other run check stays green. R11: after `not ready` send no information until `ready`. R12: on that `ready` send again at once everything from its `R`, then go on. Keep track of whether the reader is not ready.

## Hint 6: the timer
`retransmit` is red (sent again at the wrong gap) and every other check stays green: the timer is not restarted by a send or an acknowledgement. R13: restart it on both, stop it while the reader is not ready, and repeat all unacknowledged frames in order from the oldest.

## Hint 7: a repeated request
`once` is red (the register was read again for a repeated request) and `sequence` too, while `reads` and `framing` stay green. R14: a request frame received again is not answered again and gets `ready` only, with no new `ml_reg_read`. Check `N(S)` against `vr` before answering.

## Hint 8: a silent reader
`idle-end` is red (the meter sends too long after the reader's last frame) and `sequence` too, while `reads` and `long` stay green. R15: after 2 s without a good frame end the association, send nothing more and refuse until a new connect, and stay silent by 2.8 s. Survive the short silence.
