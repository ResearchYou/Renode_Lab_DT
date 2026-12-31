# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read all the starter code first, then skimmed problem.md. It is basically HDLC with a sliding window (window 1..4), RNR flow control, 200 ms retransmit timer, and a 2 s idle disconnect. TODO marks are clear. Toolchain is Zephyr/west which I do not know, but I only touch src/ml_frame.c and src/meterlink.c like the statement says. I will write the two pure functions and rewrite the state machine in one go before running anything.
Plan: ml_may_send = (vs-va)&7 < window; ml_acked = (nr-va)&7 if <= (vs-va)&7 else 0. In meterlink keep va (oldest unacked), per-S offsets/lengths, msg buffer, max_info and window from connect, rnr flag, retx timer. Burst on request/ack, resend outstanding on RR after RNR, resend all from va on timeout, duplicate N(S) -> RR only (no reg read).
Typed 118 lines (over the 70 pace but within 140 allowance). `check` passes all 5 host cases including ml_may_send and ml_acked.
Before run 1: expecting window/long/RNR/retransmit to work first time, though I wrote a lot blind. Sending the full window synchronously in one loop so timing should be well under 25 ms.

## Block 1, run 1 (~min 35)
Doing: full level 2 rewrite in ml_frame.c and meterlink.c.
Expect: most checks green; maybe retransmit timing or request/answer edge case wrong.
Result: 44/44 on the first run, all 18 checks green. Simulator ran 34.9 s in 14 s wall time, no timeout. Retransmit, RNR resume, repeated request and 2 s idle all behaved.
Feeling: confidence 5/5, satisfaction 5/5. Honestly this is standard HDLC framing + sliding window; doing it from the spec in one pass felt like writing a CAN-TP/link-layer state machine at work.
Next: done, write feedback.json. Only grudges: Zephyr build setup is opaque (west/Kconfig), and the lab says the host run uses "cc" while I only got it through the `check` wrapper. README of Renode is thin, but did not need it.

BLOCK DONE

