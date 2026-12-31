# Journal of Cristian Neagu

## Block 1, run 1 (~min 15)
Doing: wrote CRC-16/CCITT-FALSE bit loop and frame_parse in frame.c (source: problem.md section 3). host tests went 9/9 green via check. Then hacked level-2 bits into control.c: buffer bus bytes, accept broadcast/node frames, sync software corridor clock with slew_ppm, wait for grid phase 0 before MAIN green, holdover uses last rate, fault flashes yellow until RESET. Pattern-matched the level-1 loop rather than rewriting.
Expect: build and host-tests green; hopefully bus-filter, corridor-offset, fail-safe-flash at least partially.
Feeling: confidence 3/5, tired already. Copied a lot of lines in one go, might have missed something around cycle alignment/ped timing.
Next: run twin and read first red check.

## Block 1, run 1 result (~min 40)
Result: 23/34 points, 13/17 checks green. Build, host-tests, startup, conflict, phase-order, min-green, pedestrian, no-dark, bus-filter, holdover, fail-safe all pass. Red: cycle-split (cycle lasted 16462 ms = double 8233), corridor-offset (5.8 ms late), slew-limit (cycle jumps by 8226 ms), green-wave (missed a green).
Read: my MAIN green at AR_CROSS end checks gph <= 5, but phase durations are counted in local ms while corridor clock slews, so when the corridor clock is a few ms fast gph is past 5 and I wait a whole extra cycle. Need phase timers in corridor time. Also typed 99 lines in one block, block cost 39.6 min, oops.
Feeling: confidence 4/5, frustration 2/5. Penalty for typing too much hurts the leaderboard.
BLOCK DONE

## Block 2, run 2 (~min 42)
Doing: phase timers now use the corrected corridor clock (pnow) instead of local now, so a full cycle is exactly cycle_ms of corridor time and AR_CROSS ends on the grid. Also ped remaining-cross calculation uses pnow.
Expect: cycle-split, slew-limit, corridor-offset and green-wave go green; maybe a small late edge remains within 5 ms.
Feeling: confidence 4/5, frustration 1/5. Short fix, cheap on typing this time.
Next: run twin.

## Block 2, run 2 result (~min 45)
Result: 25/34, 14/17. Fixed cycle-split and slew-limit. Still 3 red: controller 3 starts MAIN green 5.6 ms late during the silence, corridor-offset same, green-wave band starts 0.4 ms after platoon (limit 0).
Read: crystal3 is slow ~283 ppm, my sync correction was based on nominal loop now and quantised integer ms, so my clock sat ~1-4 ms behind and drifted in the silence. Green wave needs sub-ms accuracy. Now I track real uv_now_ms deltas and use a PI on fractional us error with a bias term for crystal offset.
Feeling: confidence 4/5. Close, want all green.
Next: run twin.

## Block 2, run 3 result (~min 50)
Result: 18/34, regressed: skipped a cycle on all controllers late in run, caused pedestrian miss and wave fail. But clock error itself looked sub-ms (last cycle started 0.4 ms after grid).
Read: once AR_CROSS ends at phase 1..5 ms I start late and then keep that 4-5 ms late offset every cycle because phase timers restart from pnow instead of grid; eventually >5 and I skip a cycle. Fix: start phase_start aligned to grid (pnow - gph) in WAIT_ALIGN so the next cycle lands back on 0.
Feeling: frustration 3/5, one-line fix though.
Next: run twin.

## Block 2, run 4 (~min 52)
Doing: WAIT_ALIGN sets phase_start = pnow - gph.
Expect: all checks green.
Feeling: confidence 4/5.
Next: run twin.

## Block 2, run 3 (~min 47)
Doing: updated corr clock advance to real local delta; sync loop uses err_us with proportional 200 ppm/ms plus integral bias (50 ppm/ms per sync), clamped 600 ppm. Silence holds last ppm (bias near crystal offset).
Expect: corridor-offset, holdover and green-wave pass; maybe tiny residual <0.5 ms.
Feeling: confidence 4/5, mild worry PI windup but errors small after first snap.
Next: run twin.

## Block 2, run 4 result (~min 55)
Result: 34/34, 17/17 checks green, verdict pass! MAIN green off its offset by at most 1.8 ms, cycle off 1.8 ms, cycle length change 1.2 ms, green wave band 0.999 of MAIN green, silence off 1.0 ms. All four controllers.
Feeling: confidence 5/5, happy. The loop is slow (2-3 min per run) but report is clear about the first red check. Typing penalty in block 1 annoying; one big paste cost 40 minutes.
BLOCK DONE