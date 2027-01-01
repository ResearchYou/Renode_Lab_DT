# Journal of Darius Stan

## Block 1 (~min 0)
Skimmed problem.md for the examples. Saw "1.2 m/s" and 10x bench speed; 9000 mm -> 750 so width/12 rounded up. Starter says write clearance_ms and seq_aspects first. Doing that now, only the two easy functions. Expected: quick check maybe partly green.
Result: clearance and the lamp mask passed their lines; plan functions and seq_step still fail (I just left them as starter). Feeling: confidence 3/5, frustration 2/5. Next block: plan.c and seq_step.
18 typed lines this block, under the 20-line pace.
BLOCK DONE

## Block 2 (~min 20)
Doing: plan.c functions from the statement examples, and seq_step with the six phase durations (yellow 300, all red 100, green from plan). Expect: host quick check all green. Feeling: confidence 3/5, still mostly guessing C syntax.
Result: all 8 sample tests pass. Feeling: confidence 4/5, surprised it compiled first try. Next: the actual control loop.
18 typed lines this block.
BLOCK DONE

## Block 3 (~min 40)
Doing: uv_control start-up flash 1200ms, all red 500ms, then the six-phase cycle on absolute times. No button yet. Expect: startup/cycle checks green, pedestrian red. Feeling: nervous about C sleep timing.
Result: 15/18, everything except pedestrian passed on the first twin run. Feeling: confidence 4/5, the twin even says my cycle is 2.4 ms off. Next block: button and pedestrian phase.
BLOCK DONE

## Block 4 (~min 74)
Doing: add button debounce (ignore close edges within 25 ms) and run ped walk 300 ms + flashing clearance during CROSS green. Expect: pedestrian check green.
Note: rewrote the loop to poll every 2 ms (with sleep) instead of the big helper; check compiles and sample tests pass. Typed 40 lines this block (over pace, cost 40 min). Next block: run the twin.
BLOCK DONE

## Final (~min 80)
Ran the twin: 18/18, pedestrian fixed, all checks green. Feeling: confidence 5/5, pretty hyped, though I basically rewrote the loop into a 2 ms sleep-poll and got lucky with C syntax. The statement was long and hardware-heavy but the examples and "check" saved me. Done.

