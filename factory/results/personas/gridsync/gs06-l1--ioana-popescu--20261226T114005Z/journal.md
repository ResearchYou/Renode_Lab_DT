# Journal of Ioana Popescu

## Block 1 (~min 5)
Read problem.md top to bottom, then pmu.c, gridsync.h, state.h and the stubs. I know C structs and byte arrays from PCLP but big-endian parsing and the PTP message layout are new to me (source: problem.md section 3). Started with ptp_parse and ptp_build_delay_req as section 7 says. I had to look up that correctionField is signed 1/65536 ns and that division truncates toward zero (source: problem.md glossary).
Doing: wrote ptp_msg.c parse/build.
Expect: the parse and length sample tests pass, exchange tests still fail since exchange.c is untouched.
Result: build PASS. Host tests only 37 of 56, failures are exchange-3-follow-up, exchange-5-delay-resp, not-mine and lost-messages — all because exchange.c is still stubs. Parse/build seem fine. The run cost longer than I planned because I typed 47 lines (block cost 37.6 min).
Feeling: confidence 3/5, frustration 2/5. My parses look ok, but I am a bit worried about the foreign-message tests.
Next: exchange.c with the identities, matching and offset formula.

## Still block 1 (~min 42)
Doing: wrote exchange.c and state.h: identities, Sync/Follow_Up/Delay_Resp matching (domain, source, seq, requester), ms/sm, offset = (ms - sm)/2 - asymmetry (source: problem.md sections 2, 4, 5; gridsync.h comments). I had to type and retype because the typing allowance was nearly full, so the file ended up very cramped with many statements per line.
Expect: the exchange, not-mine and lost-messages host tests should go green; servo and quality cases will still fail since those are stubs.
Feeling: confidence 3/5, frustration 3/5. The line budget made me squash the code and I am not sure it reads nicely, and I have not run it yet.
Next: implement servo_update and quality_update, then run the twin.

BLOCK DONE

## Block 2, run 2 (~min 45)
Doing: wrote servo.c (step on first offset; then PI with P=6 and integral K=9 at 8 samples/s, clamped to +-200000 ppb) and quality.c (LOCKED after 4 consecutive offsets within 500 ns, drop to UNSYNC above 750 ns). I guessed the gains because I have not done control theory before; the problem says many work (source: problem.md section 5).
Expect: exchange host tests go green now; servo and quality maybe pass their simple cases, but my gains may need tuning in the simulation.
Feeling: confidence 3/5, frustration 2/5. Still uneasy about the crowded one-line code in exchange.c, but the logic matches section 4 as I read it.
Result: everything passed! 56/56 host cases, all nodes LOCKED at 2.02 s, largest error 0.076 us quiet, 0.083 us warm-up, 0.096 us with foreign messages, LOCKED 100 % after 15 s, rate error 0.86 ppm, 7-8 requests/s. 22/22 points.
Feeling: relief 5/5, confidence 4/5. I am surprised the gains I guessed worked on the first try.
Next: none, the lab is finished.

BLOCK DONE

