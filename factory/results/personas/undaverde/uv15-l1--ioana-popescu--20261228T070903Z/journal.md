# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the whole problem once. Rule section is a lot. Started with clearance_ms, seq_step and seq_aspects from the starter comments and section 3. clearance: 1.2 m/s and bench 10x faster -> width/12, round up. offset: travel-2 mod cycle. corridor: (corridor-offset) mod cycle. Had to rewrite the pure functions once because my control loop was too many lines for the block (typing-left said 156 lines, over allowance), so I reverted control.c and plan.c and kept seq.c for now. Of, my first real block eaten by typing budget.
Feeling: confidence 2/5, frustration 3/5. Next: run check on seq.c, then write plan.c and control.c in small pieces next block.

BLOCK DONE

## Block 2, check and first run (~min 31)
Did plan.c (offset = travel-2 mod cycle, corridor phase = (corridor-offset) mod cycle, slew clamped +/-600) and control.c (startup flash 1000 ms, all-red 400 ms, then cycle with button debounce 50 ms and pedestrian walk 300 + flashing clearance). Had to compress code twice to fit the 50-line block allowance: typing-left said 84 then 57 lines, now 47. Of, still learning how the typing counter works.
Check: 8 cases, 0 failed. Next: first run-twin; I expect startup and maybe cycle to pass, pedestrian probably has bugs.

Run 1 (seed 1140283536): 13/18. Startup failed because I forgot to actually show all-red after the flashing, and pedestrian missed presses queued in the same main green. Fixed both: all-red now shown for 400 ms, and pending requests can be served back-to-back.

Run 2 (seed 1211120514): startup flash lasted 999.3 ms (limit 1000..2500), because of tick rounding. I changed the flash to 1200 ms. Pedestrian still failed: 3 walks for 4 presses, because two back-to-back walks had no red gap and the grader counted them as one phase. Added a 100 ms red gap between queued walks.

Run 3 (seed 1358733278): 15/18. Startup passed, only controller 2 press at 14.947 s missed: the walk would have come exactly a cycle later, too close to the limit. Fixed by starting a walk during the current CROSS green if a press arrives after CROSS green already started and there is still time before MAIN green.

Run 4 (seed 2084458635): 18/18, all checks pass. Pedestrian worst delay 0.993 cycles, walk off 0.06 ms, clearance off 0.40 ms.
Feeling: confidence 5/5, relief 5/5. Nu mai vreau sa vad degetul pe buton.
Next: done.

BLOCK DONE

