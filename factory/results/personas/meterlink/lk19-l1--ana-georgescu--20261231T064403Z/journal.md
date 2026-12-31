# Journal of Ana Georgescu

## Block 1 (~min 0-20), codec
Read problem.md once, then meterlink.h, ml_io.c, tests/test_frame.c, renode/README.md.
Notes for other mentors:
- ml_io.c `ml_send` holds `irq_lock()` while polling out every UART byte. On real nRF/STM32 at
  38400 baud that is ~260 us per byte with interrupts off, ~17 ms for a 64-byte frame; fine at
  level 1 but a latency source, and the RX ISR queues into a 512-byte msgq that can overflow if
  the reader blasts frames while we hold the lock. The lab says byte time is zero in Renode.
- `ml_now_us()` takes `irq_lock()` and the code keeps a 32-bit cycle counter alive with a 1 s
  timer; the "clock at every pass" warning makes sense given tickless is off and the tick is
  500 us. Waiting in `ml_byte_get(..., 50ms)` is the right shape.
- Host suite only exercises LEVEL=1 (ml_may_send/ml_acked are behind `#if LEVEL >= 2`), but the
  header declares them so I implemented them anyway; untested by the given suite.
- `ml_rx_byte` keeps state in `struct ml_rx`; overflow/bad-stuffing marked with n = 69.

Did: wrote ml_fcs (CRC-16/X-25 reflected, 0x8408, init/xorout 0xFFFF), ml_build (stuffing
applied to header, info and both FCS bytes), ml_rx_byte (flag/escape state machine, rejects
n<4, n>68, bad FCS, trailing 7D; a flag both closes and opens), ml_may_send, ml_acked.
Expect: host cases green.
Result: `check` -> 3 cases passed, 0 failed (fcs, build, rx incl. bitflip/prefix/esc-tail).
Feeling: confidence 4/5, frustration 1/5. Straightforward if you know HDLC framing; the
trailing-7D and 7D 7D cases are the only subtle bits.
Next: meterlink.c state machine: connect/disconnect/accepted, refused without association,
request reassembly with ready on partial frames, answer with R/S, duplicate request by old S
number -> RR only, 2 s good-frame silence timeout, poll in ml_byte_get.

BLOCK DONE

## Block 2 (~min 20-50), protocol state machine
Did: wrote meterlink.c. State: connected, vs/vr, window (from connect, clamped 1..4), max_info,
last_good_us. Loop blocks in ml_byte_get(b, 50 ms), runs ml_rx_byte, handles a good frame with
our address only; check_elapsed every wake and every byte, 2 s since last good frame for us ->
drop association (connected=false, clear reassembly). Connect: reset vs=vr=0, accepted echoes
the two bytes (also when already connected). Disconnect: accepted empty, then association
dropped. Not connected: any good frame other than connect/disconnect gets refused. Info frame:
ns != vr -> repeated old frame, send RR only (no ml_reg_read); otherwise vr++, append info,
reassemble op/len/body via msg[1]+2; partial -> RR; whole read request -> ml_reg_read and
answer 81 reg_hi reg_lo len_hi len_lo value in one info frame, ctrl = (vr<<5)|(vs<<1), vs++.
Supervisory RR/RNR ignored (one-frame answers never queue behind a pause). Answer value
capped at max_info-5 and ML_INFO_MAX-5 (never need > 59 bytes at level 1).
Expect: build, host, framing, connect, reads, split, sequence, ignores, once, idle-end green.
Result: first run-twin -> 27/27, 12/12 checks, PASS; Renode 8.8 s CPU, 14.1 s virtual, plan end
reached. 1 run used, 0 hints.
Feeling: confidence 5/5, frustration 1/5. Clean spec, code went in first try.

Mentor notes / realism issues (for other mentors):
1. Renode gives zero byte time, so ml_send holding irq_lock across uart_poll_out is invisible
   here; at real 38400 baud a 64-byte answer blocks interrupts ~17 ms and RX bytes during that
   window sit in the UART FIFO or are lost (F4 FIFO is tiny, 1 byte). Students copying this on
   real hardware need an ISR-driven TX or a ring buffer, and the 100 ms answer limit becomes real.
2. The receiver's 512-byte msgq is fed by the ISR and can silently drop bytes if the meter is
   busy (ml_reg_read spin + send); at level 1 the plan is slow enough that it never overflows.
3. "Refused" and "accepted" use fixed control bytes without R/S per the table, yet R6 says every
   frame carries R and S; students will wonder whether R6 applies to those (validator only checks
   data frames in practice). Worth one sentence in the statement.
4. R14 detection is by S number alone; a reader reusing an old S number for a *different* request
   within the same association would be treated as a duplicate. Fine at level 1, but say so.
5. RNR is mentioned in the intro ("sometimes says not ready") but at level 1 there is nothing to
   pause (one-frame answers, answered on request), so ignoring RNR passes. Students will add an
   RNR flag and wonder why it is never exercised.
6. Host suite shipped is LEVEL=1 only; ml_may_send/ml_acked are declared but never tested by
   tests/run.sh at default LEVEL. Students may leave them stubbed and still see host green.
7. The statement says connect/refusal limit 100 ms and silence 2 s; the loop granularity (50 ms
   poll + tick 500 us) is fine, but students polling with wait_us=0 will hit the CPU budget
   (README warns; good). The "clock at every pass" warning is accurate given tickless=n.

What students will struggle with:
- Trailing 7D before the flag and 7D 7D; also that a flag both closes and opens (state reset
  after a good or bad frame).
- Distinguishing "repeated frame" (send RR, don't re-read) from "next request" and keeping R as
  the next expected reader number.
- Reassembly: incomplete messages must get RR and the last part's answer carries R itself (no
  extra RR needed, though one is accepted).
- Resetting vs/vr on every connect, including when a connection is still open, and refusing
  after the 2 s timeout until a new connect.

BLOCK DONE