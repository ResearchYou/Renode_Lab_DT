# Journal of Darius Stan

## Block 1 (~min 0)
Problem is huge, lots of text, mostly skimmed. No input/output examples like Codeforces, just tables. Found 5 TODOs in bmca.c, filter.c, servo.c, quality.c. Took hint 1, it talks about ptp_parse but that file already looks finished? Weird. Started with bmca_compare because it is just comparing numbers like sort key in Python. Wrote the comparison (priority1, clock_class, accuracy, variance, priority2, identity) and a small array of 16 masters with 2000 ms timeout (source: problem.md section 3 and "a master is gone when Announces stop", one lost Announce allowed).
Expect: build ok, host test for compare maybe green.
Result: build PASS, trusted-inputs PASS. Host 88/115, first 5 FAILs are all filter (expected -4408 within 300, got -1366 — that's the raw offset ignoring late ms and asymmetry). 12 sim checks not run because host suite failed. So bmca probably ok, still filter/servo_hold/quality_lost TODO.
Feeling: confidence 2/5, frustration 2/5. At least it compiles, like wrong answer instead of runtime error. 27 failing cases but report only shows 5.
Next: filter median + asymmetry. Maybe taunt is late ms makes ms bigger, so median of offsets. Also need asymmetry subtract (formula in glossary literally says offset=(ms-sm)/2 - asymmetry).
## Block 2 (~min 29)
Took hints 3 and 4. Hint 3 confirms asymmetry formula: offset = (ms-sm)/2 - asymmetry (source: hint 3 + glossary). Hint 4 about exchange bookkeeping, but exchange.c looks already done. Wrote filter: store last 9 offsets, sort and return median, return false until buffer full so first late samples don't go to servo. servo_hold returns integral_ppb (the learned crystal error, not the last rate with P-term noise). quality_lost returns HOLDOVER if was locked else UNSYNC. Bumped masters timeout earlier to 2000ms so HOLDOVER before 2.5s.
Expect: host filter late tests green, maybe all host tests pass and simulation runs.
## Block 2, run 2 (~min 35)
Result: host 115/115 PASS! But simulation never LOCKED; error plot swings +-3 us, sawtooth. Took hint 13: median of five answers two samples late (quarter second); use softer servo two thirds KP and half KI. My median of 9 was worse. Changed filter window 9->5, KP_X10 28->19, KI 2->1.
Expect: oscillation gone, LOCKED within a couple seconds.
Result: 31/31 PASS! All 15 checks green. Locked at 7.67 s slowest, error stayed under 0.57 us, holdover 0.549 us max, recovery 0.99 s. Host 115/115.
Feeling: confidence 5/5, frustration 1/5. Cool sim, the graph jumping +-3 us was funny once I knew it was my median too big.
Next: done, give feedback.
BLOCK DONE