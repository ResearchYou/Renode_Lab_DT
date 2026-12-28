# Journal — Cristian

## Block 1, start (~min 0)
Skimmed problem.md and datasheet sections 6, 9, 10. Wrote both pure functions straight from the formulas (CRC bit loop with 0x1021/0xFFFF, compensate with int64 casts) and the driver: reset 0x0F=0x5A, sleep 3.5ms, poll ID, one 25-byte PROM frame, CRC check, then 100ms loop: write CONTROL single-shot OS_8, sleep 5ms, one 7-byte read from 0x10, print. Expect host tests pass and most checks green on first run. Feeling: confidence 3/5, frustration 1/5. Next: run check then run-twin.
Result (check): host suite all checks passed on first try. Typed 81 lines so block is costly (32.4 min) but under allowance.
Feeling: confidence 4/5, frustration 1/5. Next: run-twin.
Result (run 1): 18/18, all 12 checks pass on first run (run A and run B both good). Done.
Feeling: confidence 5/5, frustration 0/5. Fast loop, happy. Next: nothing, leaderboard points secured.
BLOCK DONE