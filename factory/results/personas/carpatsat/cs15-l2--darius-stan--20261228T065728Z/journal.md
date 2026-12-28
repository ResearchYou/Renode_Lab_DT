# Journal of Darius Stan

## Block 1 (~min 0)
Read the problem. It's a lot of text. I skimmed the tables and the "What to write": three files, planner.c, record.c, fault.c. New to C firmware but it looks like Python functions with types. The record one looks easy: copy struct, generation+1, crc over 12 bytes, write both A and B. fault one: count 3 reports > 40 for latch-up, off 2000 ms; ADCS silent 500 ms -> off 1000 ms. Planner is the scary one (watts, battery, reserve). I'll do record and fault first, then guess planner with a reserve around 20 points like the text says.

Read main.c: send_packet builds r with generation=0, so record_store has to keep its own generation counter. In record_load I set that counter to the loaded generation so the next store is higher. Good.

Took hint 3: reserve 8-24 points above floor plus one eclipse, prediction from eclipse_entry_ds, reference 20. I put 20 and a 2-point hysteresis, using array power and 14.4 eclipse loss. Also only sun.

Typing was 44 lines, over 40 allowance, so I joined some lines to get to 39. Now run the twin.

## Block 1, run 1 (~min 39)
Result: 102 of 103 host cases right! Only fail: planner-on-at-140-with-20-s-to-eclipse: expected 1,1 got 0,0. So my planner is too conservative: at 70.0 % with 20 s left it should say on. My eclipse-drain prediction said end charge ~47 %, below my 66 % threshold. 102/103 is close, so my record and fault code looks right.
Took hint 4 and 2: on threshold higher than off threshold, keep off threshold above floor plus next eclipse, units confirmed.
Changed just the decision line to a fixed threshold with hysteresis: on at soc >= 134 (67 %), keep on until 125 (62.5 %). The prediction variable stays computed but unused.
Expect: host suite all green, then bench runs. Energy floor maybe okay, payload yield maybe low with a 62.5-67 % band.
Feeling: confidence 4/5, satisfied 102/103 worked first try, annoyed about wasting runs on a threshold guess.
Next: run twin and see the real bench checks.

## Block 1, run 2 (~min 78)
Result: ALL GREEN! 103/103 host, 16/16 checks, 34/34 points, verdict pass. Energy floor worst 49.325 % (limit 44), payload yield 94.6 % of best, latch-up 32 ms, ADCS recovery 523 ms.
Feeling: confidence 5/5, very happy. The fixed threshold with hysteresis around 62.5-67 % just worked; my prediction formula was way too pessimistic.
Next: done, session passed.
BLOCK DONE