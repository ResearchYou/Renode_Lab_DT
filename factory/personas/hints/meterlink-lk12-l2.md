# Hint ladder: MeterLink, level 2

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
