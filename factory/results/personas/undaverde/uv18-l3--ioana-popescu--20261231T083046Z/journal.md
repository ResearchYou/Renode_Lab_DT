# Journal

## Block 1, start (~min 0)
Sat down and read problem.md once, then opened the four firmware files. I understand the level 2 code roughly: the control loop has SYNC, RESET, fault handling and a phase machine in seq_step, and the new PLAN/PREEMPT/RELEASE frames are being ignored. plan_decode is just a stub returning -1.

I know C from PCLP, so the frame struct and big-endian bytes look familiar. I have not seen CRC or emulators before, but crc16 is already written, good. I will start with the easy pure function plan_decode (section 3 says exactly what to reject), run the host check, and then try to add plan change and preemption to control.c. I am a bit anxious about the timing rules and the phase machine.

Plan for this block:
1. Write plan_decode in frame.c.
2. Run bash firmware/tests/run.sh.
3. Skim control.c sections and start adding PLAN/PREEMPT handling.

## Block 1, after check (~min 20)
Doing: wrote plan_decode in frame.c (check type PLAN, len 12, main < cycle, decode big-endian cycle/main/offsets, cross = cycle - main - 800). Ran `check`.
Result: tests: 10 cases, 0 failed. That made me happy.
Then I tried to write all the plan-change and preemption logic in control.c at once. When I typed `typing-left` it said 103 typed lines, over the 50-line allowance, so the block would be rejected. I got a bit stressed, then reverted control.c back to the starter so this block only contains the 16 lines of plan_decode. It is annoying because now control.c is unchanged again, but at least the pure function passes and I will do the control logic carefully next block.
Expect next: add the frame handling for PLAN/PREEMPT/RELEASE first, then the phase transitions, keeping the typed lines under 25-30 per block.
Feeling: confidence 2/5, frustration 3/5 (of, typing allowance).

BLOCK DONE

## Block 2, before run 1 (~min 20)
Doing: added PLAN/PREEMPT/RELEASE parsing in control.c. On PLAN I store pending plan; at the AR_CROSS -> MAIN green boundary I switch to the new plan and enter WAIT_ALIGN to start the MAIN green on the new grid. For PREEMPT I cut the current green to CUT_GREEN_MS (only after min-green and only when no pedestrian phase is running), keep the normal yellow/all-red sequence, then enter PH_PREEMPT_G with the requested group. On RELEASE I leave PH_PREEMPT_G through yellow/all-red and go to WAIT_ALIGN to rejoin the grid. Also blocked new pedestrian starts during preemption so pending requests wait.
Result of check: 10 cases, 0 failed, compiled. Typing was 38 lines this block (over my 25 pace, costs about 30 min).
Expect: control compiles on twin, maybe plan-change and preemption work or reveal timing bugs.
Feeling: confidence 2/5, nervous because I wrote a lot without testing on the twin.

Waiting to press Run.

## Block 2, run 1 result (~min 22)
Result: build FAILED. control.c:144: conflicting types for 'pending' - I named my new plan variable `pending` but there is already an int `pending` for pedestrian requests. Of course. Renamed it to pending_plan and reran check: 10 cases, 0 failed.
Feeling: a bit silly, frustration 2/5. I should read my own variable declarations before adding names. Now pressing Run again.

## Block 2, run 2 (~min 25)
Doing: pressed Run without further changes.
Result: 39/39 PASS. Build passed, host tests 85/85. Plan change passed (0.740 of two cycles), preemption passed (399 ms to green, back after 0.499 cycles). Everything else passed too.
Feeling: very relieved and happy, confidence 5/5, frustration 0/5. I did not expect all the level-2 checks to stay green after my edits. I was not familiar with Renode or CRC before, but the starter code and problem.md explained enough.
Next: write feedback.json.