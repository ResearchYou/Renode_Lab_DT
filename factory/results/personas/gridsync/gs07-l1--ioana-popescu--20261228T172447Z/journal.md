# Journal of Ioana Popescu

## Block 1, start (min 0)
Read problem.md once top to bottom, then pmu.c and gridsync.h. Section 3 gives the message bytes. I know structs and arrays from PCLP, but big-endian I have to do byte by byte (source: problem.md section 3). Starting with ptp_parse and ptp_build_delay_req as section 7 says.
Feeling: nervous 3/5, the protocol is new to me. Next: write ptp_parse.
Done: wrote ptp_parse (checks version, type lengths, big-endian fields, signed correction /65536) and ptp_build_delay_req (memset 54, type 1, version 2, length 54, own identity, seq, master identity at byte 44). Source for layout: problem.md section 3. Typed 25 lines, block time used up. Next block: exchange.c.
Feeling: confidence 3/5, not sure the correction divide truncates right for negative but problem says toward zero and C does that.

## Block 2 (min 20)
Did: wrote state.h, exchange.c with filtering by domain/source and seq and requester (source: problem.md section 4), exchange_offset = (ms-sm)/2 - asymmetry (source: section 8 glossary). Also tried servo: first call step, then rate = -(3*offset + integ/32), integ += 9*offset (PI I guessed from control class; I know derivative/integrator from math). quality LOCKED when |offset|<500 ns, back to UNSYNC at >=700.
Check: all 12 sample tests pass, 0 failed. Confidence 4/5 now.
Before run: expect acquire and maybe accuracy pass if gains okay.
## Block 2, run 1 (~min 56)
Result: build pass, trusted pass, but native host 55/56: parse-announce got -1. I looked at my length table and I had 64 at index 15 instead of 11 (oops, counted the zeros wrong). Source: host test failure output.
Fix: need[11] = 64.
Feeling: annoyed at myself but relieved only one byte. Next: rerun twin.

## Block 2, run 2 (~min 60)
Result: ALL PASS 22/22! Host 56/56. All three nodes LOCKED by 4.07 s. Largest quiet error 0.053 us; thermal 0.131 us; foreign messages 0.099 us; error while LOCKED 0.465 us; rate error 0.56 ppm; 6-8 Delay_Req/s. I am really glad the servo gains I guessed worked on the first real simulation. I even understand what the correctionField and the exchange matching do now.
Feeling: confidence 5/5, relieved I can finish before the two hours.
BLOCK DONE

