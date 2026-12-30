# Journal of Ioana Popescu

## Block 1 (~min 20)
Read problem.md top to bottom and looked at starter `ml_frame.c` and `meterlink.c`. The frame codec already works; only `ml_may_send` and `ml_acked` were stubs.
I filled them using modulo-8 subtraction for outstanding frames and newly acknowledged frames (source: problem.md "ml_may_send/ml_acked" and host test examples).
Ran `check`: all 5 host cases passed, including the LEVEL 2 acked cases. Feeling: confidence 4/5. Next: think about `ml_run` window, not-ready, retransmit and idle timer.
Typed lines this block: 8.
BLOCK DONE

## Block 2 (~min 50)
Doing: added window/max field state, chunked the long answer to `maxf`, sent frames while `ml_may_send`, stored copies in `slot[]` for later resend, took acknowledgements with `ml_acked`.
Expect: long/frame-size/window-limit/window-used pass; not-ready, retransmit, idle and later requests maybe not yet.
Result: run-twin gave 18/44, 9 checks passed (framing, connect, frame-size, window-limit, window-used, host tests). Many reds cascade: at step 2 the reader drops frame 4 (`lose_i=4`), our window fills and never retransmits, so later reads aren't answered, and idle timeout is still missing. I can see `READ 606d` in reader.log but no RX answer because all 4 window slots are still unacknowledged.
Feeling: confidence 3/5, frustration 2/5. E clar ca imi trebuie retransmiterea si timerul de inactivitate.
Next: implement RNR pause/resume, 200 ms retransmit from `va`, and 2 s idle timeout.
Typed lines this block: 37.
BLOCK DONE

## Block 3 (~min 76)
Doing: added `resend_all()` and the 200 ms retransmission timer restarted on send/ack and stopped while `rnr`; handle RNR by pausing and RR by resending from `va` then filling the window; added 2 s inactivity timeout clearing the connection and refusing later frames; poll timeout reduced to 10 ms.
Expect: retransmit, not-ready, idle-end and the cascade checks go green.
Result: run-twin passed everything: 44/44 points, 18/18 checks, verdict pass. I was surprised it fixed all 9 reds in one run, but they were all waiting on retransmission and the idle timeout.
Feeling: confidence 5/5, relief. Mi-era teama ca o sa dureze mult mai mult.
Next: session passed; write feedback.
Typed lines this block: 32.
BLOCK DONE

