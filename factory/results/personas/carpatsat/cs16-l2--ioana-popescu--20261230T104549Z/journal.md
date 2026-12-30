# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the level 2 statement from top to bottom (source: problem.md). Three files to write: planner.c, record.c, fault.c. Level 1 modules stay. The bench numbers scare me a bit: 7.6-8.4 Wh, eclipse 14.4 %, floor 46 %. I do not know CRC32 or Renode, but the crc32 function is given, so I just call it on the first 12 bytes as the comment says.

Plan: do record.c first because the contract is very explicit (two copies, generation, crc). Then planner.c using the predictive rule with reserve 20 (the reference does 20, source: problem.md "Energy planning"). Fault.c next block because of the 50 line block limit.
Feeling: confidence 3/5, anxiety 3/5. The timing/energy part is new to me.

## Block 1, end (~min 32)
Doing: wrote record.c (both copies with same new generation and crc, record_load picks valid higher generation) and planner.c (predicts charge at eclipse with payload off, threshold 46+14.4+20 = 80.4 %, small 1-point hysteresis). I did not touch the level 1 modules.
Expect: both should compile; did not run yet because fault.c is still empty. Typing-left says 40 lines typed, block costs 32 minutes. I should have split the files more evenly across blocks.
Feeling: confidence 3/5, frustration 2/5 (block limit). Next block: write fault.c and run the twin.
## Block 2, before run 1 (~min 52)
Doing: wrote fault.c: counts consecutive EPS reports > 4.0 W, on 3 keeps payload off 2000 ms (two 4.5 W inrush reports are reset by the 4.0 W report). ADCS: remembers last rate_new time, if switch bit 0 is on and no report for 500 ms keeps ADCS off for 1000 ms, resets timer on release; 400 ms gap is ignored.
Expect: build passes, native tests mostly green. Fault rules should work but I wrote it fast.
Feeling: confidence 2/5, nervous about the exact ms boundaries. I will run the twin now.

## Block 2, after run 1 (~min 55)
Result: 34/34, 16/16 checks passed on CS_SEED=662395743. Host suite 104/104. Energy floor worst 57.6% vs 44, payload yield 51.4%, power cut 1020 ms vs 2000, latch-up 12 ms vs 500, ADCS recovery 545 ms vs 800.
Feeling: huge relief, confidence 5/5, satisfaction 5/5. I actually thought the planner threshold 80.4% would be too conservative, but it passed the yield check at 51.4%. Did not need hints.
Next: done, write feedback.
BLOCK DONE

