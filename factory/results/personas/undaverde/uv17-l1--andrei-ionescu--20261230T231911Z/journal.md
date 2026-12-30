# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 0)
Read the starter code first, then skimmed problem.md. Implemented plan.c, seq.c and a control loop with start-up flash 1500 ms, all-red 500 ms, then cycle and pedestrian phase with 40 ms contact debounce (source: problem.md sections 3-4, corridor.h comments). First check failed clearance_ms because I used the wrong 10x factor; fixed to ceil(width_mm/12), sample tests now pass 8/8. Expect the twin to show the cycle and maybe reveal timing/pedestrian issues.
Feeling: confidence 4/5, frustration 1/5. Renode/board setup is new to me but the pure C is straightforward.
Next: run-twin.

## Block 1, after run 1 (~min 37)
Result: 15/18, 10/11 checks. Startup, conflicts, phase order, min green, cycle split all PASS. Pedestrian check FAIL: controller 1 clearance lasted 699.6 ms vs 669 +/-10 (my flash updates only wake on 50 ms polling so the clear ends up to 50 ms late; also start/end of clear not exact wake events). Controllers 0/2/3 report 0 walks within one cycle for a press: console shows two presses 1.1 s apart during the same MAIN green (15.217 and 16.308); my pending counter serves them on consecutive cross greens, so the second wait is > one cycle (7.7 s vs 6.54 s). Also need debounce check: first rising edges at 7.110, 15.217, 16.308 etc., bounces within 20 ms are correctly ignored by 40 ms window.
Feeling: confidence 3/5, frustration 2/5. The board side worked first try; the timing of flashing and queued button presses is what bit me. Typical embedded timing stuff.
Next: make the control loop wake exactly at ped clearance start/end and flash edges; handle two requests within one cross green or serve queued presses without missing the one-cycle limit.

## Block 2, before run 2 (~min 34)
Doing: rewrote the loop to wake exactly at walk end (ped_t+300), every 50 ms flash edge, and clearance end; ped_t now tracks a phase start and the loop can serve a second queued request in the same CROSS green after a 20 ms PED red gap, as long as the phase fits before next MAIN green (source: run-01 failure report and BTN console log showing two presses in one MAIN green).
Expect: clearance within +/-10 ms and both presses served within one cycle.
Feeling: confidence 4/5, frustration 1/5. This is classic timer-edge scheduling.
Next: run-twin.

## Block 2, after run 2 (~min 36)
Result: PASS 18/18, 11/11 checks. Pedestrian: walk after at most 0.439 cycles, walk off 0.40 ms, clearance off 0.40 ms. Cycle off 3.00 ms, MAIN green off 1.00 ms, min green 2688 ms. All rules green.
Feeling: confidence 5/5, frustration 1/5. The fix was purely exact event scheduling and not coalescing button presses; the Zephyr/Renode side is simple once you know the harness gives you millisecond sleeps and edge timestamps.
Next: write feedback.

