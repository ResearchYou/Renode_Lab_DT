# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (main.c, control.c, seq.c, plan.c, frame.c). Looks like a bare-metal state machine I could follow. Skimmed problem.md then: level 3 adds PLAN frame decoding and PREEMPT/RELEASE. I know CAN frames/CRC and state machines from work, Zephyr is new but I do not need much of it here.

Implemented plan_decode (source: problem.md "The new pure function", big-endian payload, cross = cycle - main - 2*300 - 2*100). In control.c I latch a pending PLAN and switch at the next cycle boundary into PH_WAIT_ALIGN until the new grid; I also shorten the disturbed cycle after min green so I reach a boundary fast. Added PREEMPT/RELEASE latch: cut the green safely after CUT_GREEN_MS (1300), wait for any running pedestrian walk+clearance, go through yellow/all-red, hold PH_PREEMPT_G until RELEASE, then yellow/all-red and re-align to the grid. Updated seq_aspects PH_PREEMPT_G to keep the pedestrian aspect when CROSS is preempted. (source: problem.md "The rules" R11/R12)

Feeling: confident 4/5, a bit annoyed that `check` is a terminal command and not a normal build button. Next: run check for the host tests.

## Block 1, check 1 (~min 12)
Did: ran `check`.
Result: 10 cases, 0 failed; check also says 95 typed lines this block, costs 27.1 min.
Feeling: confidence 4/5, irritation 3/5 — over the 20 min pace just from writing the whole solution in one go, like I do at work. Next: run the twin once to see if the full scenario passes.

## Block 1, run 1 (~min 27)
Did: ran the twin with the full level 3 implementation.
Result: ALL GREEN, 39/39 points, 19/19 checks. plan-change 0.370 of allowed, preemption commanded green after 1076 ms (limit 2500), back on grid 0.455 of allowed. Host pure functions 85/85. Runtime wall 154 s, CPU 163 s under 250.
Feeling: confidence 5/5, very satisfied. First try, no hints. The 1 ms CUT_GREEN_MS=1300 and waiting for ped clearance + yellow/all-red got preemption within 1076 ms? Wait, report says 1076 ms worst case, so the cut and ped wait worked. I still think Renode/Zephyr tooling is slower than Keil/CubeIDE but the code itself is straightforward register/state-machine work.

BLOCK DONE