# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md carefully. Terms I had to look up in the glossary: PTP, correctionField, ppb/ppm, portIdentity, grandmaster, cable asymmetry, BMCA, servo, PI controller. "ms" and "sm" are NOT milliseconds (short names for master->node / node->master path times).

Equations before coding:
- ms = t2 - t1 - corr(Sync) - corr(Follow_Up)
- sm = t4 - t3 - corr(Delay_Resp)
- cable symmetric => offset = (ms - sm)/2  (clock minus master; positive = clock ahead)
- correctionField: divide signed 1/65536 ns by 65536, truncate toward zero.
- Controller plant: offset grows by (crystal error + commanded rate) * t. Sample rate 8 Hz, dt = 0.125 s.

Plan: start with ptp_parse and ptp_build_delay_req (section 7 says start there), test with check.

Doing: writing ptp_msg.c with big-endian helpers and input checks (header length, version low nibble 2, known type, message length, length field == received bytes).
Expect: sample parse tests pass; exchange test still fails because exchange.c is a stub.
Result: check: all 6 parse/build checks green; 5 exchange checks red as expected. First attempt was 79 typed lines (over hard allowance), so I compacted the file to 44 lines.
Feeling: confidence 3/5 (parse clear from table; exchange rules in section 4 will need care), frustration 2/5 (typing-line limit caught me by surprise).
Next: exchange.c with matching rules from section 4.

## Block 2, start (~min 29)
Doing: wrote exchange.c state machine with section 4 filters (domain 0, source == master, Follow_Up matches open Sync seq, Delay_Resp matches last unanswered request + requester == own). offset = (ms-sm)/2 (asymmetry 0 at level 1). Also store identities and stamps in state.h.
Check: sample tests all 12 green (had a typo has_ms/have_ms, fixed).
Expect on twin: samples count ~8 per second, offsets around the true clock error (servo still stub, so rate stays 0).
Feeling: confidence 4/5, relieved the exchange test passes exactly.
Twin run 1: build PASS, trusted-inputs PASS, host suite 45/56. The 5 named failures are all servo cases (first offset must be a step: step=1, step_ns=+273235410 for offset -273235410, rate 0; later rate opposite sign to offset; after 40 offsets of one sign rate still opposite sign; after zero offset |rate|>400 ppb so the integral remembers crystal error). 11 host failures in total, so quality.c also fails its cases (stubs). Simulation checks not run until host suite passes.
Next: implement servo (PI) and quality. I have 39 typed lines this block already, so I stop here to stay under the 60-line allowance.

## Block 3, start (~min 55)
Doing: servo.c first call step=-offset; later PI rate=-(4*offset + 4*integral), integral += offset*0.125, clamp +-100000 ppb. quality.c: |offset|<700 ns for 8 consecutive samples -> LOCKED, otherwise UNSYNC.
Expect: host servo/quality cases pass; then simulation runs. I am a bit worried about the 8-sample wait and the 700 ns threshold in the host quality cases, and about whether Kp=4/Ki=4 tracks the 2 ppm thermal drift within 1 us.
Feeling: confidence 3/5, nervous about my first time designing a discrete controller on a real test.
Result: run 2 PASSED all 22/22! Host suite 56/56. LOCKED by 3.58 s on all nodes; largest error 0.068 us (quiet), 0.129 us (thermal), 0.058 us (foreign messages), 0.236 us while LOCKED; locked 100% after 15 s; no step after first LOCKED; max rate error 0.57 ppm; 6-8 requests/s.
Feeling: confidence 5/5, very happy the PI gain calculation matched the simulation. Slight surprise that the quality threshold/wait was accepted by the hidden host tests too.
Feeling about the lab: mathematically very satisfying once the offset and rate equations are clear, but the wording has many undefined abbreviations (PTP, PMU, ppb, BMCA, correctionField) and the formula was only in the glossary, not in section 2. "ms" and "sm" being nanoseconds was confusing even though the statement warns about it. The typing-line limit in the session was also surprising (my first file was over the allowance and had to be compacted).

BLOCK DONE