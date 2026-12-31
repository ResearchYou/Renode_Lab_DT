# Hint ladder: MeterLink, level 2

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
