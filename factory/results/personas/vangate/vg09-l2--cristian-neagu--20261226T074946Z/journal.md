# Journal of Cristian Neagu

## Block 1 (~min 0)
Sat down, level 2. Grepped TODO(level 2): all in gw_isotp.c, gw_uds.c (VIN + drops) and diag_thread in main.c. Level 1 already looks done. Plan: fill the ISO-TP tx side, the two UDS reads, then wire the FC loop in main.c. Aiming for green checks fast.

### Run 1 (~min 10)
Did: ISO-TP tx FF/CF + FC parsing + STmin, VIN and drop-counter UDS reads, FC/sleep loop in diag_thread (source: problem.md "Level 2").
Expect: build and native-tests green, UDS reads and timing pass.
Result: all 14 checks green, 23/23 points, host tests 230/230. UDS latencies max 340 us. Done in one run.
Feeling: confidence 5/5, frustration 1/5. Nice, leaderboard points secured. Copied the SF shape for FF/CF and it just worked.
Next: nothing, submit.

BLOCK DONE