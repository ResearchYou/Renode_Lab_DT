# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, skimmed the level 1 code and headers. Notes for mentors:
- Level 1 control uses a 1 ms absolute-time loop; I will keep that and add a fixed-point
  corridor clock (ms*1e6) with ppm slew, 1 ms SYNC frames carrying big-endian time.
- R1/R14 all-red may stretch while waiting for the grid, so startup and RESET both wait in
  all-red for corridor_phase == 0.
- Fault line high latches PH_FAIL_FLASH until a valid RESET addressed to broadcast or 0x10+node.
- Frame parser: validate length exactly, CRC-16/CCITT-FALSE; other addresses ignored.
- Skeptical about one line in the statement: "Two presses before the same CROSS green ... get
  two phases in that green" needs cross_ms >= 2*(300+clear+50); assuming plan was sized for it.
Wrote frame.c (CRC + frame_parse) and rewrote control.c. Next: host check, then one twin run
to see the plan numbers (cycle_ms, offsets) and whether the grid/slew mechanics hold.
Update: host check passes 9/9. First run-twin now; expect grid/cycle checks to be the stress point.
## Block 1, run 1 (~min 39)
Doing: ran the twin. Result: 30/34, 16/17 checks pass. Only green-wave fails:
"green band starts 0.4 ms after the platoon that left controller 0, limit 0 ms" at 16.037 s.
All safety, bus filter, grid (2.0 ms), slew (1.2 ms), holdover (1.8 ms), pedestrian and
fail-safe checks pass.
Feeling: confidence 4/5, frustration 2/5. The failure is a clock-tracking accuracy issue, not safety.
Diagnosis: plan cycle=8019 offset=0,1232,2352,3855. Lamp logs show controller grid errors
range -1.2 ms..+1.6 ms relative to bench time (c0 -1.2, c1 -0.8, c2 +1.6, c3 +1.4 ms).
The P-only slew (-200 ppm/ms) needs a steady error of crystal_ppm/200 = up to 1.5 ms just
to cancel a 300 ppm crystal, so controllers sit at opposite sides and the 2 ms wave lead is eaten.
Next block: add slow integral term (estimate crystal ppm) to the slew so phase error settles near
0, leaving only ~±0.5 ms timestamp quantization; then re-run. Also note typing pace: first block
cost 38.8 min because I typed 155 lines; keep edits tiny next block.

## Block 2, run 2 (~min 39)
Doing: added integral term i_ppm (Ki=0.15 ppm/us of error per SYNC) to the slew; the P term
stays -200 ppm per ms, total clamped ±600 ppm. Expect phase error to settle near 0 instead of
crystal_ppm/200, tightening grid error across controllers below the 2 ms wave lead.
Expect: green-wave passes, other timing checks stay green (slew cycle change still <6 ms).
Result: 34/34, 17/17 checks pass. Green-wave narrowest band 1.000 of MAIN green; grid error
down to 1.0 ms max, slew change 1.2 ms, holdover 1.0 ms. Solved in two runs, ~40 min char time.
Feeling: confidence 5/5, frustration 1/5. The lab is realistic in structure; the only sharp edge
is the green-wave check with zero stated tolerance: a plain P-only slew leaves a crystal/200
steady-state phase error (up to 1.5 ms) that eats the 2 ms offset lead, so a student who follows
the statement literally with slew_ppm alone can fail by 0.4 ms. Mentors should explain PI
(error integral) or a tighter phase lock, not just slew.
Notes for mentors: (1) state that RESET restart still waits for the grid in all-red; (2) mention
that SYNC arrival timestamps are integer ms, so sub-ms grid tracking needs filtering; (3) the
"two presses before the same CROSS green" rule needs enough cross_ms for two walk+clearance
cycles; worked in the given plan but worth checking.
BLOCK DONE

