# Journal — Darius Stan

## Block 1, before run 1 (~min 12)
Doing: read the problem mostly for the scoring table, filled in planner.c, record.c and fault.c. Planner uses the "charge at eclipse with payload off" idea with a 20-point reserve above floor+eclipse. Record writes both copies with same generation and CRC, loads higher valid generation. Fault counts 3 reports > 40 for latch-up (2s off), and 500ms silence -> ADCS off 1s.
Expect: build maybe passes, some checks green (record/fault maybe).
Feeling: confidence 2/5, tired but this is like Codeforces, submit and hope.
Result: 15/16 checks green on first submit! Only R14 latch-up red. It says payload switched off at 60727 for a 4.0 W transient, and payload on again after 50 ms; worst -186 ms. Also "no inrush, no 4.0 W or no latch-up". My planner probably toggles payload near its threshold and my fault counter may be resetting wrong.
Feeling: confidence 4/5, surprised almost everything passed, but R14 is confusing.
Next: fix fault latch logic and planner hysteresis.
## Block 2, before run 2 (~min 40)
Doing: I saw the bug: my planner predicted using payload-on rate when on and payload-off rate when off, so it flipped off/on every 50 ms near the threshold. Changed it to always predict with payload off (matches the statement's reference "predicts the charge at eclipse with the payload off" + 20 point reserve).
Expect: no more 50 ms toggling, R14 latch-up should pass now.
Result: ALL 16/16 checks green, 34/34 points! R14 latch-up worst=31 ms, yield 54.2%, floor 60.6%.
Feeling: confidence 5/5, pretty hyped. The sim was cool, problem was way too long to read though.
Next: done, session passed.
BLOCK DONE