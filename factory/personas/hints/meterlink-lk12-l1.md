# Hint ladder: MeterLink, level 1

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
