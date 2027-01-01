# Journal of Darius Stan

## Block 1 (~min 0)
Sat down, skimmed problem.md mostly the examples. It's C, first time. Starter says TODO(level 2) in slidestage.c: second axis, stop, mark/slip, home. Looks like a lot of hardware stuff. Let me just submit what's there and see the verdict like Codeforces.

Result: 9/35, build and host tests green. First request is home and it never gets answered, so everything else is blocked. Took hint 1: do homing first (source: hint 1). Makes sense, nothing else is judged until home answers.

## Block 1, before run 2 (~min 20)
Doing: wrote ss_home with blocking pulses, copied the ramp idea from ss_interval_us. Fast approach negative up to 800 steps/s, brake, back off 20 steps positive past the switch, then slow 100 steps/s until the switch stays closed 5 ms. Both axes x then y, answer done 0,0. This home stuff is way more hardware than Python. Typed 37 lines, pace tool says this block costs 37 min now. Oops.
Expect: home turns green, maybe some later checks start getting judged.
Feeling: tired 3/5, confidence 3/5. The switch bounce thing I just poll 100us for 5ms, hope it's enough.

Result run 2: twin couldn't judge, used 430 s CPU (limit) at 9.8 s virtual. First time I see that "processor time" error. My homing loops spin on ss_now_us with k_busy_wait, probably that burns CPU. Changed the waits to k_usleep where the wait is long, kept tiny busy wait at the end for the pulse timing.
Next: run again.

Result run 3: still fail, now 4/35 because run broke early. Request 1 home got answered done in 1.3s! But LOST accel when reversing after back-off, and request 3 home never finished: stage log shows x stepping positive for ~4900 steps at 100 steps/s. Found it: hdir[0] stayed -1 from the first home but the move set the DIR pin to +1, so hstep skipped ss_pin_dir and drove the wrong way. Also back-off ends at 800 steps/s then I reverse straight away, hence LOST accel.
Feeling: frustration 4/5, tired 4/5. Close on the home but two bugs. CPU also 204 s, still much more than the reference 21.5 s according to the statement, need less spinning.
Next block: sync dir/DIR after move, slow down the back-off so reversal does not lose a step, reduce busy wait.
BLOCK DONE

## Block 2, before run 4 (~min 40)
Doing: fixed the two home bugs: sync hdir/hlast from the x move state before homing, and made the back-off slow (100 steps/s) so the reversal is not a jump from 800. Also removed the unused fast variable uses (source: my run 3 stage log).
Expect: home green, R1 not stuck at request 3, no LOST in homing. Moves still only x, y will stay 0.
Feeling: tired 4/5, confidence 2/5, but at least the log explained it.

Result run 4: 15/35! Home-no-loss-enable-soft-limit-pause-deadline green. R10 still fails on y at request 3: the y switch was closed at the start of that home (it stopped closed after home 1), and my closed-at-start back-off was slow. Changed it to a 35-step fast positive profile (peak 800, ends at 100) before the fast approach. Also need y moves, line, stop, slip later.
Next: run again to see if home goes green.

Result run 5: still 15/35, R10 same message on y request 3. Took hint 2: fast drive in with ramp, brake, slowly back to open and 15 more, slow in until closed 5 ms; read switch a whole step after pulse. My x home passes, and y home 1 passes. Realized request 3 y starts at the home switch still CLOSED because request 2 is a move to y=3500 and I ignore y! So in the real run y would be away from home. Stop debugging this and add y.
Feeling: tired 5/5, frustration 4/5, but 15/35 is something. Need y, then line, stop, slip.
Next block: second axis motion.
BLOCK DONE

## Block 3 (~min 60)
Doing: big rewrite of the move code for two axes, line moves, stop and slip. Deleted the old one-axis timer code; added per-axis pos/dir/last_us arrays, answer with both axes, minor-axis cumulative step function for straight lines, and finish(). Timer ISR and ss_move still to write, so it won't build yet.
Expect: next block wire the ISR and move, then run. First run may have LOST steps on line minor axis or slip bugs.
Feeling: tired 5/5, but the plan is clear: one timer tick moves major, minor steps from the cumulative formula; stop brakes with reversed ramp; fault on mark mismatch brakes and subtracts slip.
BLOCK DONE

## Block 4 (~min 80)
Doing: wrote start_brake and timer_isr for two axes, line minor stepping, stop braking and mark mismatch fault. Typed 40 lines exactly (had to move ss_start to next block because it went 10 over).
Expect: next block add ss_start and ss_move and fix homing state to arrays, then build. 
Feeling: tired 5/5, worried the braking interval index or minor axis rotor acceleration will be wrong.
BLOCK DONE

## Block 5, before run 6 (~min 120)
Doing: added ss_start, two-axis ss_move with line coupling (major axis timer, minor steps by cumulative rounding) and refusal on either axis, synced homing with the new arrays. Typed exactly 40 lines.
Expect: y moves now land, line moves stay near path, slip faults, stop brakes. Maybe all green or a new error on path/lost.
Feeling: very tired 5/5, heart racing, submit and read verdict.

Result run 6: 35/35 PASS! All checks green first try with the new engine. Honestly didn't expect that after the C mess. The trick was the minor axis following the major by cumulative rounding, braking by walking the ramp backwards, and the mark mismatch check. Home was the annoying part.
Feeling: relieved 5/5, still tired 5/5. Done, going to sleep.