# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md. It's a serial protocol thing like HDLC, lots of text. Saw "Where to start": implement ml_may_send and ml_acked in ml_frame.c, host tests go green. Those are the two little pure functions, like Python, fine. The rest is C pointers/bytes stuff I'll look at after.
The window check: unacknowledged frames = vs - va mod 8, true if less than window.
ml_acked: nr - va mod 8, if bigger than vs - va then nr was never sent -> 0. Otherwise that's how many new ones.
Feeling: confidence 3/5, tired already but this part looks easy.
Next: run check to see host tests.

## Block 1, check (~min 5)
Result: 5 cases passed, 0 failed! host-tests green. Nice, like passing samples on Codeforces.
Feeling: confidence 4/5. Compiler/linker stuff didn't bite yet.
Next: submit to the twin to see the verdict.

## Block 1, run 1 (~min 8)
Doing: nothing else changed yet, just hitting Run to see where we stand.
Expect: host tests green, maybe some sim checks red because TODOs.
Result: 13/44. Host tests green, framing/connect/sequence/build pass. Reads fail, split fails, long answer 64 bytes short and bigger than announced 39. Window not used, nothing retransmitted, idle gives up at 5.7 s (actually short silence?). Lots of red.
Feeling: confidence 2/5, annoyance 3/5. Too many moving parts. But at least we got points.
Next: read the level 2 TODOs in meterlink.c and fix the short read first (says request not answered in time, weird since starter passed reads at level 1?).

## Block 2, run 2 (~min 20-55)
Looked at reader.log: reads actually got answered fine at first; the long 780-byte answer only sent 64 bytes and then the reader sat waiting, so everything after failed. So fix the long answer first.
Did: kept window/max from connect, added va (oldest unacked), saved slots, send_pending sends chunks of max_info while ml_may_send, take_ack moves va using ml_acked and restarts timer, RNR sets busy and RR clears+resends pending. Also clearer disconnect resets.
Expect: reads, split, ignores, long, frame-size, window-limit, window-used green. retransmit/not-ready/once/idle maybe still red (didn't add timer or dup check yet).
Feeling: confidence 2/5, this was a lot of C lines, not sure about mod-8 indexing.

## Block 2, run 2 result (~min 59)
Result: 18/44, 9/18 checks. frame-size and window-limit went green. Long answer now sends 4 frames of 42 then stops at 168 bytes because one frame got dropped and I haven't wired the retransmission timer into ml_run yet. Reads/split/etc still fail after the long one stalls. Also idle-end still fails ("association was given up"), probably because of the stall.
Feeling: confidence 2/5, annoyed 4/5. Tried to add the timer but ran over the 40-line typing limit so reverted it for next block.
Next: add retransmit timer + resend on RR after RNR + clear state on idle end.

BLOCK DONE

## Block 3, run 3 (~min 59)
Did: added resend_outstanding, called it from ml_run when the 200 ms timer expires and from RR after RNR, added the timer to the wait time, and cleared retx/busy state on idle expiry.
Expect: long/reads/split/ignores/window-used/once/idle-end go green, maybe retransmit/not-ready too.
Feeling: confidence 3/5, hopeful this is the big unlock.

## Block 3, run 3 result (~min 81)
Result: ALL GREEN! 44/44, 18/18 checks. retransmit, not-ready, idle-end and all the rest passed.
Feeling: confidence 5/5, genuinely surprised it worked on the first twin run after that. Tired but happy.
Next: done, write feedback.

BLOCK DONE

BLOCK DONE