# Journal of Cristian Neagu

## Block 1, pre-run (~min 10)
Skimmed problem.md once, didn't reread. Filled all four empty files: CCSDS header packing/parsing, tc_check in the stated check order, mode machine with calm/fast counters, HK fields. Typed ~90 lines.
Expect: host tests maybe green; bench checks maybe green first try.
Note: over the 100-line allowance at 119, pulled modes.c back out to write next block. 82 lines left in block.
Feeling: confidence 4/5, tired 2/5. 2am, pizza was good. Let's hit Run.
Result: build PASS, trusted-inputs PASS, host 49/66 — all the red lines are modes-* because I pulled modes.c out. Good, my ccsds/tc/hk code seems fine.
Next: put modes_step and modes_switches back in next block, rerun. Block cost 32.8 min.
Feeling after run: confidence 3/5, frustration 1/5 — my own fault for typing too much.
BLOCK DONE

## Block 2, run 2 (~min 35)
Doing: put modes.c back in, compacted this time under the pace: SAFE on eps_new soc<80, leave on leave_safe, calm/fast consecutive counts <200 / >500, switches table.
Expect: host suite all 66 green, bench checks start running.
Result: 24/24, 11/11 checks, all green! Host 66/66, everything passed first bench run. Sequence count wrap worked, SAFE trip 48ms, ACKs 55ms.
Feeling: confidence 5/5, happy 5/5. Leaderboard points secured, going back to pizza.
Next: none, done.
BLOCK DONE

