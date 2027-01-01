# Journal of Ioana Popescu

## Block 1 (~min 4)
Read problem.md top to bottom. This is a cascade controller in control.c: outer altitude error -> vz_cmd, inner vz error -> throttle with PI, plus modes and a spin-up ramp (100 us per 10 ms = 20 us per 2 ms step). The starter just has TODOs. I will write modes, cascade, limits, anti-windup and ramp in one go (careful, I only have 50 typed lines this block).
Wrote control.c: modes, cascade (outer 1.8*(sp-z), vz limits -1..2), inner PI ff=0.62 kp=0.9 ki=10 with conditional anti-windup, ramp 9*dt. Had to compact lines to fit 50-line block allowance (37 typed, costs 29.6 min). Ran `check`: all 16 sample checks PASS.
Before run 1: expect the flights to be the real test (gust, payload, brownout, failsafe).
Result: run 1 host suite failed at 49/50: largest sink speed 1.334 m/s vs limit 1.2. Flights not run. The notes said real speed overshoots the command, so -1.0 is too fast; I'll limit sink to -0.85 next block.
Feeling: confidence 2/5, frustration 3/5. All sample tests passed so I thought it was fine, but the hidden suite caught the sink overshoot.
Next: change the lower clamp on vz_cmd from -1.0f to -0.85f.
BLOCK DONE

## Block 2 (~min 30)
Doing: changed sink command limit -1.0f -> -0.85f in control.c (source: run 1 host failure "largest sink speed 1.334 m/s").
Expect: host suite passes, flights run.
Feeling: confidence 2/5, nervous.
Result: still fails, 1.215 m/s, barely over 1.2. Overshoot is about 1.4x command.
Changed again to -0.75f for margin. Expect 1.1 m/s or less.
Result: 15 of 16 checks pass! Only "quiet throttle" fails: total variation 3.764 vs 3.5 on flight 1. Sink speed ok (1.134).
Changed inner gains kp_v 0.9 -> 0.65 and ki 10 -> 8 to smooth the throttle. Expect variation under 3.5 while hold stays ok.
Result run 4: lowering the gains made sink overshoot worse (1.243 > 1.2), host suite failed again.
Fixed by reverting gains to 0.9/10 and adding a small low-pass on the speed error ev (snaps on big changes, tau 20 ms) to smooth throttle noise. check passes 16/16.
Result run 5: host sink speed 1.25 again (the filter added a little lag). Lowered sink clamp to -0.62f. Ran out of runs for this block (4 used), will run next block.
Feeling: confidence 3/5, annoyed that each run draws new noise and sink is right at the limit.
BLOCK DONE

## Block 3 (~min 50)
Doing: running with sink clamp -0.62f (changed last block) and the ev low-pass filter.
Expect: host suite sink speed passes, quiet throttle total variation under 3.5, all 16 checks green.
Feeling: confidence 3/5, hopeful.
Result run 6: host passed! But quiet throttle got much worse (32.7 vs 3.5) and failsafe slowest descent 0.199 vs 0.2. The ev low-pass filter oscillated with the 40 ms motor lag and 20 ms barometer delay. Removed the filter, lowered kp_v to 0.80 (expect ~10.7% less variation than 3.764) and sink clamp to -0.60. Expect quiet throttle ~3.4 and descent ok.
Result run 7: ALL 16 checks PASS, 30/30 points, verdict pass! Quiet throttle 3.209 and 3.464 (close to 3.5), failsafe landing 50.3 s and 49.1 s, slowest descent 0.280/0.289. Host suite passed 50/50.
Feeling: confidence 4/5, relief. It works, though I am a bit nervous that quiet throttle 3.464 is close to the 3.5 limit on other random draws.
Next: done, write feedback.
BLOCK DONE

