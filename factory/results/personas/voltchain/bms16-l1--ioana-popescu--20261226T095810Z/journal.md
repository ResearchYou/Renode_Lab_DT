# Journal of Ioana Popescu

## Block 1, start (~min 0)
Sat down, read problem.md once from top to bottom. It is long and there are many terms I have
never seen (CRC, Renode, coulomb counting, derating). The chain and bms files already look
filled in; the TODO stubs I can see are in proto.c: soc_update, limits_update, protect_update
(balance_update is already written). I began with SoC, then limits, then protection, using
proto.h and the expected values in firmware/tests/test_proto.c.

Doing:
- soc_update: first call sets all 16 cells to SOC_INIT_CELL (0.72); coulomb-count uses the
  module 1 shunt current (positive discharge, 0.1 A), dt_ms, 1 virtual second = 60 pack seconds,
  cell 6 capacity 10 Ah so its SoC moves twice as far; rest timer adds dt_ms when |I| <= 0.5 A,
  and after 2000 ms all cells take the mean of soc_from_ocv_mv(mv[i]).
- limits_update: vmax for charge_table, vmin + hottest module for discharge_table; any invalid
  module or age > 500 ms gives 0/0 and leaves the charge latch alone; latch steps down only,
  goes to charging=false at 0 A, and re-arms only when the table is back at 12 A.
- protect_update: flags OV >= 4200, UV <= 2850, OT >= 60.0 C, COMMS if !link_ok; open_request
  only on a cell/thermal fault, only with mains closed and |I| <= 50 A, and one-shot via
  p->opened (cleared when the fault is gone).

Expect: all three TODO functions compile; host checks should mostly pass, protect comms must
not open contactors.
Result: typed 48 lines according to typing-left (a bit over the 25-line pace because my first
versions were long and I rewrote them more compactly); block said it costs 38.4 min. I have not
run the twin yet; next block I will run it and look at the report.
Feeling: confidence 3/5. The latch wording confused me at first but the test
charge_latch_ends_with_charge showed what it wants. The block counter surprised me — I
should keep the next block under 25 lines if I can.

BLOCK DONE

## Block 2, start (~min 38)
Doing: first run of the twin with soc_update, limits_update and protect_update filled in.
Expect: firmware builds; precharge/address/comms should work because bms.c/chain.c were already
filled; maybe some limits, protection, balancing or SoC checks fail. Looking at the report to
see the actual failing checks.
Feeling: confidence 2/5, nervous about the long Renode run and the report.

Result: run 1 build failed: proto.c:227 expected identifier, extra `}` at end of
protect_update. Of, my compact edit left a duplicated brace. Deleted the extra brace.
Next: run-twin again.

Result: run 2 passed all 18 checks, 34/34 points! AUTO_ADDRESS at 0.303s, F6 detected at
1.018s and retried at 1.223s, F4 comms limits 0/0 at +292 ms and recovered, F5/F8/F9 handled,
F7 OV flag and mains opened at 35.210s after 120 ms within 50 A, SoC 400/400 within +-5 % and
within +-2 % after rest, cell 13 bled for 2.99 s of the rest window, max module 3 at 51.8 C
with derating to 55 A. 0 bad frames, busiest chain segment 7.8%. Session done, all checks green.
Feeling: confidence 5/5, very relieved — the only real bug was an extra brace from my compact
edit. I would rate the lab 4/5: the comments and tests were helpful, though the terminal not
letting me run the host tests directly was a little annoying.

BLOCK DONE