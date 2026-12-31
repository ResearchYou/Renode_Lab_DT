# Journal of Andrei Ionescu

## Block 1, start (~min 0-15)
Skimmed starter first. Zephyr? Fine, these are just C modules called from main.c. Wrote planner/record/fault in one go.
Planner: predict charge at eclipse with payload off, reserve 20, 2 points hysteresis. Battery 8 Wh, net array-1.6 W.
Record: both copies written with same new generation and CRC, generation max valid + 1. load picks higher valid gen, A on tie.
Fault: 3 consecutive EPS >4.0 W trips payload off 2000 ms; ADCS no rate report for 500 ms off for 1000 ms.
Expect: build/host maybe pass, bench uncertain. Annoyed there is no shell, using file tools.
Will run twin now.

## Block 1, after run 1 (~min 33)
Result: 16/16 checks pass, 34/34 points, first run. R11 worst 61.5 %, R12 57.8 % of best, power cut survived, latch-up and ADCS silence recovered.
Feeling: confidence 5/5, surprised it went through clean. Planner reserve 20 plus 2 points hysteresis worked out of the box; record max-valid-generation trick held up across both cuts.
Next: done, session passed on first run.
BLOCK DONE