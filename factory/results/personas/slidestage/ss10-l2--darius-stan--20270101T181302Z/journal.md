# Journal of Darius Stan

## Block 1, start (min 0)
Sat down. The problem statement is huge, I skimmed it for the examples and the rules table. It's C firmware for a stepper motor stage, never touched one. Starter already has level 1 stuff. There are TODO(level 2) comments: second axis, STOP, reference mark, home. Team gave me this "easy part" lol.

Plan: submit the starter untouched to see the verdict, then figure out what to change. Maybe take hint 1 if I'm lost.

Feeling: tired, confidence 2/5, frustration 2/5 ("why is there so much text").

## Block 1, run 2 (~min 10)
Took hints 1 and 2. Starter fails everything because request 1 is a home and ss_home is empty.
Wrote a home for both axes: slow negative, debounce 5 ms, back off 20 steps, slow negative again, answer 0,0. Source: hint 2 and starter pulse pattern.
Expect: home gets answered, later checks still fail (no fast approach, y moves, line, stop, slip).
Typing: 38 lines, oops over the 20 pace, this block will cost ~38 min.
Result: 17/37 (was 11). Home now answers and run completes. soft-limit, pause, deadline turned green. Failures: home says fast approach needs 250 steps/s (mine is 95), y doesn't move at all on line moves (position/path), slip not handled, stop not handled. The reported x on the slip move is off because we answered done but true x slipped.
Feeling: confidence 3/5, frustration 2/5. OK at least the sim does something now.
Next: fast approach in home and move y too; then stop/slip.

## Block 2, run 3 (~min 48)
Report said home fails only because fast approach needs 250 steps/s, mine is 95.
Rewrote home_axis with a ramp: start 100 steps/s, speed up by v/25+1 each step until 600 or switch closes, then brake back to 100, back off 20, slow approach and 5 ms debounce. Source: report + hint 2 + accel limit 20000.
Expect: home green; rest same failures (y, line, stop, slip).
Result: still 17/37. Home now fails "switch never opened after closing: no back-off" — the fast braking overshoots ~45 steps so my fixed 20-step back-off doesn't get past zero. Fixing back-off to keep stepping positive until the switch opens, then 20 more steps.
Expect: home green.

## Block 2, run 4 (~min 55)
Did the back-off fix while switch closed, then 20 extra steps. Source: report message.
Result: x home passed now! Failure moved to request 3 (second home), axis y "was never closed" — because y was already at zero closed, and my code didn't do the "back off fast if closed at start" branch. Made fast_until helper and handle closed-at-start by fast positive to open first.
Expect: home green.

## Block 2, run 5 (~min 68)
Refactored home into fast_until + home_axis, closed-at-start branch. Source: report + problem "If the switch is closed at start".
Result: still 17, now request 3 y says "y switch was never closed". Took hint 3 (closed 5 ms). Realized my ramp was super slow (v+=v/25, barely 400 steps/s^2, not 20000) and the closed-at-start backoff was only 2 steps. Changed ramp to v += 20000/v (true accel) and added 20 backoff steps. Source: hint 3 + accel number.
Expect: fast approach actually reaches >=250 within a few steps and home green.
Result: run failed, 64 MiB log at ~6s, busy. Spotted bug: v is uint32_t and in brake `v -= 20000/v` underflows when v<141 (e.g. 101-198), goes huge, sleep 0, infinite step spam. Changed v to int32_t so clamp to 100 works.
Feeling: confidence 2/5, frustration 3/5. Should have used int.

## Block 3, run 7 (~min 80)
Changed v to int32_t so the brake subtraction clamps instead of underflowing.
Expect: no spin, home green (or at least a real new message about home).
Result: back to 17, request1 home passes, request3 y still says "y switch was never closed". The y switch starts closed at zero after home 1; my closed-at-start backoff only stepped once at 100 steps/s. Made fast_until always take at least 20 steps so the back-off is genuinely fast positive, and removed the extra slow 20 steps.
Expect: request3 y backoff fast, then normal home.
Result: run 8 still "y switch was never closed" at req3. Tried also moving negative 10 steps then fast positive so the opening edge is fast (run 9) — same failure. Realized: request 2 is a move with a y target too (like example E8 y=2334), but my ss_move ignores y, so y stays at 0 (closed) for request 3. If I make y move, y will be open at req3 and home follows the normal 3-edge path. Next: add y axis movement.
Feeling: confidence 2/5, frustration 4/5. Spent too long on a checker edge case.

## Block 4, run 10 (~min 115)
Added y position and a blocking move_y with the same trapezoid (k_usleep intervals) called before x. Both soft limits checked, answer reports pos_y too.
Expect: y moves land on target, req3 y now starts open so home green; line moves still sequential (path red maybe deadline on line moves).
Result: 18/37. HOME GREEN! y moves too, but ss_home forgot pos_y=0 so req4 y goes to -91, and sequential y then x misses deadline on the slip move (1235ms vs 1012ms). Next: reset pos_y in home and run x timer and move_y in parallel, answer once after both.
Feeling: confidence 3/5, a bit better. Home was the closed-at-start y; making y move fixed it.

## Block 5, run 11 (~min 140)
Reset pos_y/dir_y on home, x timer now runs in parallel with blocking move_y, main waits for x_done then answers once.
Expect: y position right on all moves, deadline green again; line path still red, stop/slip red.
Result: 23/37! position and deadline green. Remaining: answers/reported + slip (all req2), path, stop.
Added to ISR: take_stop -> brake; mark check (pos>=578 vs pin) -> brake fault; decel by 20000*iv each step; on fault infer slip offset when mark closes and report true x. Source: problem R12/R13 + example E8.
Expect: stop and slip maybe green; path still red.
Result: 31/37! answers, reported, stop, slip all green. Only position (stopped move overshot target by 2 steps at req27) and path remain. Stop during decel kept stepping past target because brake branch ignored remaining count. Fixed: count done every step, braking also stops when done reaches count.
Expect: 33/37, only path red.
Result: first attempt 29/37 (stop at target while speed >100 caused lost step); then ignored stop during decel (normal ramp already stops at target) -> 34/37! Only R11 path fails (line moves 38 steps off). Everything else green including stop/slip/home.
Feeling: confidence 4/5, almost there.

## Block 6, run 15 (~min 200)
Implemented line moves: whichever axis has more steps is master on TIM2, the minor axis steps in the ISR with Bresenham rounding so both finish together. Updated pulse(axis), reversal pause for both, enable both.
Expect: path green -> 37/37.
Result: 37/37 PASS! All 17 checks green. Bresenham minor-axis stepping fixed R11; everything else stayed green.
Feeling: confidence 5/5, tired but happy. "cool sim tho", the statement was way too long for a first-year but the twin report messages were helpful.

BLOCK DONE