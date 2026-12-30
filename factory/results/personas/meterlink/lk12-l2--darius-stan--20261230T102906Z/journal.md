# Journal of Darius Stan

## Block 1 (~min 29)
Read the examples only, mostly E1-E4. Wrote ml_may_send and ml_acked with mod 8 subtraction, ran `check`: all 5 host cases green. Started level 2 in meterlink.c: added window/max, unacked offsets, timer vars and a pump() that sends chunks while ml_may_send. Not finished yet, handle_frame still mostly level 1. Stopped because typing over the 20-line pace already costs minutes.
Feeling: confidence 2/5, tiredness 4/5. Host tests green is nice points but the C hardware stuff is a lot of text.
Next: add resend_all, handle acks/RNR, split answer, idle timer.
## Block 2 (~min 36)
Added resend_all and take_ack, wired ready/not-ready handling: RNR pauses and stops timer, RR after pause resends from va and pumps new frames. Still need connect/disconnect resets, info-frame ack/repeat/answer split, and the timers in ml_run.
Feeling: confidence 2/5, tiredness 4/5. Lots of global state like C is annoying after Python.
Next: finish handle_frame (connect resets, split answer, repeated request) and the 200 ms/2 s timers.
## Block 3 (~min 27)
Finished handle_frame: reset on connect/disconnect, take ack in info frames, duplicate request sends ready only, long answer sets next_off=0 and pump() sends chunks of maxf. Added ml_run 10 ms poll with 200 ms retransmit and 2 s idle timeout. check still shows all 5 host cases green.
Expect: long/frame-size/window/timer checks maybe green on first twin, some edge cases maybe not.
Feeling: confidence 3/5, nervous about one run being wasted.
Next: run the twin and read the verdict.
## Block 3, run 1 (~min 29)
First twin: 41/44, everything green except long ("register 3a82: 607 bytes, wrong"). Found the bug by thinking about byte overflow: sent_off was uint8_t but long frames offset can be 300+. Cast to uint16_t.
Expect: long now green, all 44.
Feeling: confidence 4/5, annoyed I lost 3 points to a type like in Python? (Python ints don't overflow).
Next: rerun twin.
## Block 3, run 2 (~min 30)
Reran twin after uint16_t fix: 44/44, all 18 checks green. Yay.
Feeling: confidence 5/5, relieved. Python ints spoiled me, but the twin verdict was clear enough to find it.
Next: done, write feedback.
BLOCK DONE

