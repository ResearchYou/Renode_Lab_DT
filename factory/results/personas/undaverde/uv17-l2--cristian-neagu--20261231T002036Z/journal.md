# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md once. Level 1 code is already there; only frame.c is stubs. CRC-16/CCITT-FALSE is the classic 0x1021 start 0xFFFF loop, I've written that in Go before. I'll fill frame.c first because the host suite is red until CRC works, then deal with control.c for the grid/fault stuff.

## Block 1, run 1 (~min 20)
Did: wrote CRC/frame_parse (host tests 9/9), then bolted SYNC parsing, PH_WAIT_ALIGN before MAIN green, holdover from last SYNC, and fault flash + RESET restart onto control.c.
Expect: host green, grid maybe green, could be some timing rough edges.
Result: 24/34! build/host/startup/conflict/phase/min-green/ped/no-dark/bus-filter/fault all green. Failing cycle-split: controller 1 cycle 17388 ms instead of 8697; slew-limit same huge jump; green-wave and holdover inherit it. MAIN green off grid 5.00 ms (right at limit).
Feeling: confidence 3/5, frustration 3/5. The huge 2x cycle means my wait-for-phase-zero missed the boundary and waited a whole extra cycle. Tried resetting phase_start to nominal instead of now to reduce accumulated tick lateness.

## Block 1, run 2 (~min 36)
Did: set phase_start += duration instead of = now. Typed 98 lines this block, ugh, slow.
Expect: cycles ~8722, grid within 5.
Result: 18/34, worse on ped/grid: controllers 1,2,3 still have 2x cycles (~17440) and grid 5.2 ms; ped missed because press fell in the extra-long red. Controller 0 ok. So my threshold <=5 still misses the boundary on 1..3, maybe phase is >5 past zero at cycle end or timing reference from SYNC is off.
Feeling: confidence 2/5, frustration 3/5. It is 2 a.m., should have looked at actual lamp log. Next block: inspect log for controller 1 green edge times and figure why phase >5; probably need proper cycle-length slewing instead of waiting for an exact zero.
BLOCK DONE

## Block 2, run 3 (~min 40)
Did: saw the 5.2 ms error. My wait let green start up to 5 ms late, then the same lateness plus drift made next cycle miss my <=5 window by a hair. Fix: when I start MAIN green, subtract that lateness from the next CROSS green (plan.cross_ms = base_cross - cp), so the next boundary lands on the grid instead of drifting late. Only a few lines this block.
Expect: cycles ~8722 with small +/- changes, grid under 5, wave and holdover should follow.
Result: 30/34! cycle, slew, grid (3.77ms), holdover all green. Only green-wave left: band starts 0.8 ms after controller 0's platoon, limit 0. My greens always start 0..5 ms LATE after the grid, which eats the 2 ms wave lead in offset_for_travel.
Feeling: confidence 4/5, close. Next: start MAIN green when phase is just BEFORE zero too (cycle-1..1), and use signed error for the cross-length correction.

## Block 2, run 4 (~min 45)
Did: narrow +/-1 ms window and signed cross correction.
Expect: greens start just before grid, wave lead preserved.
Result: 23/34. Broke cycle/ped/slew again: controller 1..3 cycles 16748 = 2x 8374. The +/-1 window is too narrow for the ~2.5 ms crystal drift over an 8 s cycle, so it misses and waits a full extra cycle. Grid check still passed but wave failed because of the missed greens.
Feeling: confidence 3/5, slightly annoyed at my own window. Next: widen the acceptance back to ~cp<=3 or cp>=cycle-5 and subtract an extra 1 ms bias from CROSS so starts land slightly early instead of late.

## Block 2, run 5 (~min 55)
Did: widened window and added 1 ms bias on CROSS.
Expect: all greens slightly before grid, wave band now starts at/before platoon.
Result: 30/34 again, only green-wave fails: band starts 2.3 ms after platoon. Grid error is still up to 4 ms late; the 2 ms lead in offset_for_travel is eaten by my late starts.
Feeling: confidence 3/5. The crystal drift is +/- ~2.5 ms per 8.4 s cycle, so a fixed bias leaves one sign late. Next: estimate the per-controller drift each cycle (forgetting the previous bias) and aim to start ~1 ms BEFORE the grid, regardless of crystal sign.

## Block 2, run 6 (~min 62)
Did: added drift_est = err + bias, bias = drift_est+1.
Expect: greens land ~1 ms before grid every cycle.
Result: 18/34. Broke cycle/grid on controllers 0 and 3: cycles 14533=2x7270, MAIN green 5.6 ms off (too early), so my window was missed after an early start. Bug: I updated drift_est with the NEW bias instead of the previous cycle's bias, so after entering WAIT_ALIGN at an arbitrary phase the drift estimate went crazy negative (e.g -3), making the next bias wrong and the green start >5 ms early.
Feeling: confidence 2/5, but I see the indexing bug. Next: keep prev_bias, only learn drift from a full cycle (err + prev_bias).
Fixed prev_bias now; out of twin runs for this block (4), will test next block.
BLOCK DONE

## Block 3, run 7 (~min 60)
Result: 28/34. Fixed prev_bias worked: cycle/ped/grid/holdover green. Still failing: slew-limit (controller 0 cycle length changed 6.4 ms vs limit 6 at 46.185 s) and green-wave (band starts 1.9 ms after platoon).
Did: clamp the per-cycle adjustment to +/-5 ms of the previous one (so cycle-to-cycle change <=5), and aim 2 ms early instead of 1 (bias = drift_est + 2) so the 2 ms wave lead isn't eaten.
Expect: slew under 6, band starts before the platoon, everything else stays green.
Feeling: confidence 4/5, 2 points checks left.

## Block 3, run 8 (~min 65)
Result: 34/34, all checks green! Green wave narrowest band 0.999 of MAIN green, grid off 4.40 ms, slew 3.20 ms, holdover 3.60 ms.
Feeling: good, 2 a.m. tired but that was fast enough. The loop timing and key tricks were the CRC, wait-for-grid with signed error fed back into CROSS green, and a small drift estimate so starts land a couple ms early for the wave lead. Done.
BLOCK DONE

