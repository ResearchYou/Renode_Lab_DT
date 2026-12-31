# Journal of Andrei Ionescu

## Block 1, start (~min 4)
Read the starter first, then skimmed problem.md. Level 1 works; level 2 needs the window, announced max field, RNR, retransmit timer, duplicate request handling and idle timeout. Feels like HDLC with extra steps. Implemented ml_may_send/ml_acked and rewrote the link state in meterlink.c with stored outstanding frames, a pump function, 200 ms retransmit timer, RNR/RR handling and 2 s idle reset.
Typing budget check and host suite next before spending a twin run.

## Block 1, check and run 1 (~min 38)
Doing: ran `check`, all 5 host cases green. Then ran the twin on the first try.
Expect: level 1 checks stay green, maybe a mistake in RNR/retransmit timing.
Result: 44/44, all 18 checks pass, 34.3 s simulated. Done in one run.
Feeling: confidence 5/5, satisfaction 4/5. The Zephyr side was easy; the protocol was basically HDLC with N(R)/N(S) and I had to be careful with wrapping mod 8 and the RNR timer stop. Not bad for a Saturday.
Next: session complete, write feedback.
BLOCK DONE

