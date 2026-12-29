# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed the statement, grabbed the two stubs in sc_pure.c and filled them the obvious way: limiter nudges the bound up/down by 50 depending on ma vs limit, stalled is a signed `(now - last_edge) > limit` so the clock-skew case goes negative. Host check: 23/23 green.

Now steadycut.c: same level-1 starter, added abs-current limiter on duty, 80 ms stall trip, invalid Hall (0/7) trip, and trip just clears running so the next nonzero command restarts it. Expect build + host + idle green, probably some current or speed check red.

## Block 1, run 1 (~min 8)
Result: 24/30, everything green except peak-current (10.894 A at the jam, ~4957 ms) and over-current-time (24.4 ms). Checked motor.log: the spike is right after the jam while the bridge is still at high duty. My limiter moves 50/ms, way too slow, and I never used sc_on_overcurrent.

Changed limiter step to 250/ms, limit 3200 mA, added an overcurrent callback that knocks i_limit down 300 and re-drives immediately. Host still 23/23.
Expect: peak under 9 A and above-4 A time under 20 ms.
Feeling: confidence 4/5, annoyed I skipped the callback at first.
Next: run twin.

## Block 1, run 2 (~min 24)
Result: current checks both green! Only overshoot red: 12.78% over a raised command. Looked at the log around the 3800 rpm restart: it accelerates with the current limiter holding duty below the PI's 1000, so the PI keeps integrating (thinks it's not saturated) and then overshoots when the limit releases.
Quick fix: treat it as held when err > 0 and the PI output is above i_limit so the integral stops winding up.
Expect: overshoot green.
Feeling: tired, it's 2 a.m., but 28/30 to 30/30 hopefully.
Next: run twin.

## Block 1, run 3 (~min 30)
Result: 30/30, all 15 checks green. Overshoot fixed by holding the integral when the current limit clips the PI output. Done, taking the points and the pizza.
BLOCK DONE