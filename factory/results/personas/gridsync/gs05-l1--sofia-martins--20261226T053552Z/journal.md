# Journal of Sofia Martins

## Block 1, start (~min 5)
Read problem.md, pmu.c, gridsync.h, state.h, all stubs, renode/README.md and tests/test_samples.c.
Abbreviations I looked up / noted:
- PMU = phasor measurement unit (the statement says what it compares).
- PTP = Precision Time Protocol (IEEE 1588 is given in parentheses).
- GPS = global positioning system (not spelled out, but I know it).
- ppb = parts per billion; ppm = parts per million; statement says 1 ppm = 1000 ppb and 1 ppb = 1 ns/s.
- ms and sm are just the two directional delays in the equations (not milliseconds! confusing name).
- "Sync", "Follow_Up", "Delay_Req", "Delay_Resp" are message names; "correctionField" is not defined beyond the sentence about switches holding messages 5 to 300 us.

Math written down before coding. From section 2:
ms = t2 - t1 - c_Sync - c_FollowUp
sm = t4 - t3 - c_DelayResp
The cable delay d is the same both ways:
ms = offset + d
sm = d - offset
=> offset = (ms - sm) / 2, d = (ms + sm) / 2.
Check with sample test numbers: ms = 1012500 - 1000000 - 3000 - 1000 = 8500; sm = 2010000 - 2000500 - 2000 = 7500; offset = (8500 - 7500)/2 = 500. Matches.

Ambiguities noted:
- correctionField is signed in 1/65536 ns; sample test gives 2.5 ns -> struct value 2, so integer division truncates toward zero. I will do that.
- version field: table says "low 4 bits: 2" and for type explicitly "ignore the high 4 bits"; for version it does not say ignore, I assume same as type (test buf[1] is 2). I will mask with 0x0F.
- Announce body says "a time, 3 bytes to ignore, then fields": byte 47 is priority1, so the 3 bytes are 44..46. Clear enough.
- gc_cable_asymmetry_ns() exists in gridclock.h but section 2 says cable takes equally long both ways and host exchange_offset only sees ms/sm, so I ignore it for now (maybe level 2 / hint 11 later).

Plan for block 1: write ptp_parse and ptp_build_delay_req first (section 7 step 1), like the problem says. No run yet until exchange works, because sample test one_exchange will fail with stubs (it will call exchange stubs); actually I could run-twin to see parser results but maybe better save runs.

## Block 1, end (~min 29)
Doing: wrote ptp_parse (header checks, type/length switch, big-endian helpers, time decode, Announce fields, requester for Delay_Resp) and ptp_build_delay_req (54 bytes, own in source, master at byte 44).
Expect: compiles; sample messages() checks should pass, but one_exchange will fail because exchange.c is still TODO.
Result: no run yet. I first wrote the file in 89 lines, which was over the block allowance; rewrote it compactly to 43 typed lines.
Feeling: confidence 3/5 in the parser, 2/5 on C line-count tooling (did not expect the allowance warning). The bit masking for type/version was OK, the pointer arithmetic to offsets took me a moment.
Next: implement exchange.c matching section 4, then run.

BLOCK DONE

## Block 2, run 1 (~min 44)
Doing: filled state.h exchange struct and exchange.c. Section 4 checks implemented:
- domain == 0 and source == master (all 10 bytes) before anything;
- Sync: store seq, t2=rx_ns, correction, sync_seen=true, sync_used=false;
- Follow_Up: require sync_seen && !sync_used && seq==sync_seq, then ms = t2 - t1 - cSync - cFU and mark used; return true to ask for Delay_Req;
- exchange_sent: remember last req seq, t3, req_pending=true;
- Delay_Resp: require req_pending && seq==req_seq && requester==own (all 10 bytes), then sm = t4 - t3 - cResp, pending=false, sample_ready=true;
- exchange_start: memset and copy own/master;
- exchange_offset: (ms - sm)/2.
Expect: build passes and sample tests messages() and one_exchange() pass. Servo/quality still stubs so simulation likely fails acquire/honest-quality, but I can see the log.
Result: build passed, trusted-inputs passed. native-tests 45 of 56 right: all failures named servo-* (first-offset, ahead-step, ahead-direction, ahead-learns, ahead-remembers); it seems ptp_msg and exchange passed all their cases. Simulation not run because host suite failed.
Feeling: confidence 4/5 now on parser/exchange, 1/5 on servo because I have not written it yet. Relief that the 45 non-servo cases are right; the report is clear about which cases fail.
Next: write servo.c (step first offset, then PI rate) and quality.c (lock only after several small offsets), then run again.

## Block 2, run 2 (~min 45)
Math for servo: clock error e(t) grows as e' = crystal_error + rate_ppb. Controller u = rate = -(Kp*off + Ki*∫off dt). With Kp=8 s^-1 and Ki=16 s^-2, closed loop s^2+8s+16 (damped, ω=4 rad/s). dt=0.125 s (8 exchanges/s). First call (stepped flag false): step by -offset and reset integral to 0. Later calls: integral += offset*0.125; rate = -(8*offset + 16*integral), clamped ±200000 ppb.
Quality: count consecutive |offset| <= 400 ns; after 4 in a row say LOCKED; if locked and |offset| > 650 ns go UNSYNC. With 60 ns stamp noise and offset estimate error ~120 ns, 650 ns measured should still be under 1 us actual; I kept margin.
Expect: all host servo cases pass; simulation runs; acquire probably passes within ~1-2 s, maybe accuracy/thermal borderline. We will see actual error graph in report.
Result: all 56 of 56 host cases right; simulation passed all checks, 22/22. Last node LOCKED at 1.57 s; largest error 0.093 us quiet, 0.105 us thermal, 0.137 us during foreign messages; largest error while LOCKED 0.162 us; rate error max 1.48 ppm; 6 to 8 Delay_Req per second.
Feeling: confidence 5/5, very happy. The PI equations worked almost exactly as predicted; the rate-error check passed with lots of margin. I am also relieved the parser matched all the host corner cases on the first try — the careful reading of section 3/4 paid off.
Next: session passed, waiting for feedback form.

BLOCK DONE