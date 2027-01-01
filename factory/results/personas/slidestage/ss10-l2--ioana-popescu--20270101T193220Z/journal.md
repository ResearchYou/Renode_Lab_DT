# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem once from top to bottom, then looked at src/slidestage.c.
The pure functions in ss_pure.c seem already filled in; the TODOs are in slidestage.c:
second axis/line, homing, stop, reference mark. Honestly a bit scared of the
timer and all the level 2 rules. The statement says to keep level 1 green and
start with homing.
Doing: run the untouched starter once to see the baseline report.
Expect: 11 of 37, as the statement says.
Result: yes, 11/37; only build, host-tests, trusted-inputs, run-completes, no-loss,
enable and idle are green. Home request 1 was never answered, so most checks
were not even judged.
Feeling: confidence 2/5, frustration 2/5. The report is a bit scary, everything
depends on homing working first.
Next: start the level 2 two-axis engine. I added the state variables (positions,
directions, last step times for the 20 ms pause, decel/fault flags) and an
integer square root helper for the stopping ramp. I kept the old level 1 code
in place for now so nothing is broken while I build the new part.
Typing: 43 lines this block (over the 25 pace, so the block took 34 minutes).

## Block 2 (~min 54)
Doing: added a helper that pulses one axis and remembers its direction and
last step time (needed for the 20 ms reversal pause), and a helper that gives
the current profile speed from the shape, so a stop can ramp down from the
right speed (source: problem.md "reversal" and "stop request" rules).
Expect: still 11/37 until the engine is used; old code still runs.
Feeling: confidence 2/5. I am writing a lot without running; careful.
Next: write begin_decel and the new timer interrupt.

## Block 3 (~min 76)
Doing: wrote engine_finish (turn timer off, ENABLE low, wake main) and begin_decel
(compute stopping steps from the current speed with ss_ramp_steps and build the
mirrored ramp for braking; source: problem.md "stop request" and E3/E4).
If speed is already <= start-stop and we are in a fault, keep creeping slowly
until the mark closes so the slip size can be measured.
Expect: still builds; not connected yet.
Feeling: confidence 2/5. This is the hardest part and I have not tested it.
Next: the timer interrupt for normal steps, line moves, decel and creep.

## Block 4 (~min 103)
Doing: added arm_timer to load the next interval safely, and decel_end for
when braking finishes. In a fault it creeps on x at 100 steps/s until the mark
closes so slip_steps = commanded x - 578 (source: problem.md slip rule and E8).
Expect: builds; still not connected.
Feeling: confidence 2/5, frustration 2/5. The code is getting long and I am
not sure my creep is needed, but without it I cannot know the true position.
Next: the decel part of the interrupt, then the normal move part.

## Block 5 (~min 122)
Doing: wrote handle_decel: one step at a time down the mirrored braking shape,
keeping the minor axis stepping proportionally on a line move, and checking
the mark to measure the slip.
Expect: compiles; not connected to TIM2 yet.
Feeling: confidence 2/5. Worried about the off-by-one in the braking interval
index, but the rotor has 15% margin.
Next: write the new timer interrupt and the start/stop functions.

## Block 6 (~min 158)
Doing: wrote engine_isr, the new timer interrupt. It takes a stop request,
starts braking on stop or fault, handles braking, otherwise makes the major
axis step and the minor axis on its ceil positions for a line, checks the mark
on x, and loads the next interval.
Expect: compiles; old interrupt still connected.
Feeling: confidence 2/5, worried about so many lines without a run.
Next: the function that starts a motion (reversal pause, ENABLE, timer).

## Block 7 (~min 198)
Doing: wrote wait_pause (waits what is left of the 20 ms since the last step
when the direction changes; source: problem.md reversal/pause) and engine_start
(sets the axes, directions, ENABLE high, and arms the timer for the first
interval, which counts from the rising edge of ENABLE).
Expect: compiles; still old API used.
Feeling: confidence 2/5, a bit tired; I typed 50 lines this block, the maximum,
so it took 40 minutes. Need to be more careful about pace.
Next: connect the new engine in ss_start and rewrite ss_move for two axes.

## Block 8 (~min 230)
Doing: rewrote ss_move for both axes: refuse outside +/-25000 um with the
position held, convert absolute targets, answer done at once if delta is 0,
choose major/minor for a line move, call ss_move_shape on the major axis and
start the engine; on a fault report true x = commanded x - slip_steps.
Expect: builds once the new timer is connected; not run yet.
Feeling: confidence 2/5. Typing the big if/else took most of the block; I
checked the signs twice (source: problem.md "The requests" and E6).
Next: replace ss_start's old interrupt with engine_isr, and write homing.

## Block 9 (~min 270)
Doing: moved the level 2 state to the top of the file, connected engine_isr
in ss_start, and added engine_wait, request_stop/request_hard and start_linear
(a long constant-speed motion for homing; at 100 steps/s a constant shape is
{0,n,0,100} because ss_move_shape treats vmax==v0 as a short move; source:
problem.md "The pure functions"). Also home_backoff: drive positive fast
until the switch opens and 20 steps past it, then brake.
Expect: compiles now; ss_home is still empty until next block.
Feeling: confidence 2/5, tired; I hit the 50-line allowance again.
Next: home_one with fast approach, backoff, slow approach and 5 ms debounce,
then ss_home answers 0,0 and resets the fault state.

## Block 10 (~min 307)
Doing: finished ss_home/home_one: fast negative approach at 400 steps/s until
the switch closes, brake, back off positive 20 steps past it opening, then
slow negative at 100 steps/s; on closed hard-stop and poll the switch for
5 ms unbroken, retry if bounce opens it; both axes x then y; answer done 0,0
and clear the slip state.
Expect: now it should compile and maybe home turns green; other checks may
still fail, but at least requests get answered.
Feeling: confidence 3/5, nervous to finally run after so much code.
Next: run-twin.

## Block 10, run 2 (~min 310)
Result: 32/37! home, path, stop, slip, pause, deadline, soft-limit all green.
On request 2 (line move that slips) y lost steps "faster than 1900" after the
slip, and R3 says my y answer was 5364 um while the stage was at step 258.
Feeling: confidence 3/5, excited but annoyed at one silly bug.
Cause: in handle_decel I divided the minor steps by the braking step count
instead of the original major count, so the first decel event fired 4 y steps
at the same 526 us interval (source: report + stage.log).
Doing: changed the divisor in handle_decel from e_dec_total to e_count.
Expect: at most one minor step per major event, no lost steps, y reported right.
Result: 37 of 37, all checks green! It passed.
Feeling: confidence 5/5, huge relief. The one-line divisor bug was exactly the
problem; everything else worked on the first run. Now I even understand the
braking ramp and the mark slip check enough for the exam questions.
BLOCK DONE

