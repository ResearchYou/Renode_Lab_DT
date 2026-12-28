# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, plus pmu.c, gridclock.c, state.h and the sample tests.
Notes for mentors: the task is a clean level-1 PTP ordinary/boundary clock exercise; "correctionField in 1/65536 ns" is realistic IEEE 1588, but the 10-byte time and the 6-to-20 us fixed cable are lab simplifications. The register block makes gc_now_ns coarse (~1 ms) as documented, fine since only arrival/departure stamps are used.
Plan: implement ptp_msg, exchange (strict section 4 matching), PI servo (first sample steps, then rate only; Kp=2.5, Ki=2.0 at 8 Hz), quality with 500 ns threshold and 4 good samples.
Typing budget: wrote ptp_msg, exchange, servo, quality and state together, which came out over the 160-line block allowance (193). Pulled servo.c and quality.c back to stubs for this block and will re-add them at the start of block 2; run check now on parse + exchange.
Result: check green, 0 failed. Parse handles type/version/length table, signed correctionField/65536, time, requester, Announce fields. Exchange matches domain/source, Sync-open/Follow_Up-seq, request/answer seq and own requester, and offset = (ms-sm)/2 - asymmetry. Sample tests confirm ms=8500, sm=7500, offset=500.
Feeling: confidence 4/5, frustration 2/5. Complaint for the organisers: the typing budget counts rewrite churn very harshly — writing all five files at once cost 37 minutes of session time; a real engineer would never be charged per edited line like that. Also the harness gave no warning before the over-allowance refusal, only after.
Next: block 2 re-add servo PI and honest quality, then run-twin.
BLOCK DONE
## Block 2, start (~min 37)
Doing: re-added servo PI (Kp=2.5, Ki=2.0, dt=0.125 s, step on first offset) and quality (LOCKED after 4 samples within 500 ns; UNSYNC otherwise). Then first run-twin.
Expect: build/native green; acquire within a few seconds; accuracy/thermal should hold if loop settles; foreign-message stretches should be ignored by section 4 matching.
Feeling: confidence 3/5, curious whether timing of Delay_Resp vs next Sync matches my assumption that a new Sync clears req_pending.
## Block 2, run 1 (~min 52)
Result: run-twin passed all 11/11 checks, 22/22 points. Host suite 56/56. First LOCKED at 4.11 s (last node), worst error 0.035 us in 15-18 s, 0.165 us during thermal, 0.122 us in foreign-message stretches (resp-seq), LOCKED 100% of 15 s to end, largest rate error 0.42 ppm, 7-8 Delay_Req/s.
Feeling: confidence 5/5, satisfaction 4/5. Clean first-shot pass.
Mentor notes / realism: the PI loop with Kp=2.5, Ki=2.0 at 8 Hz is benign; the only subtle parts are correctionField units (1/65536 ns, signed, truncate toward zero) and section 4 matching (domain, full 10-byte source/requester, Sync/Follow_Up and request/response seq state, one answer per request). In real Zephyr/PTP I would use the subsys/net/lib/ptp structure and hardware timestamping; here gc_now_ns is ~1 ms coarse but frame rx/tx stamps are exact, which is the right model. The twin's 5-300 us switch holds with correctionField are realistic enough, though the perfectly constant 6-20 us symmetric cable and the deterministic 5-stretch foreign-message injection at 28-39 s are lab-like.
What students will struggle with: byte order and signed 64-bit correctionField; forgetting to check the request's requester identity (answers to another port of own clock); accepting a second Delay_Resp or an old Follow_Up; forgetting truncation toward zero; and quality honesty vs. the 500 ns noise floor. I used no hints. Advice to organisers: the typing-line accounting (rewrites count, no prior warning, 148 lines cost 37 min) is the least realistic part of the session.
BLOCK DONE

