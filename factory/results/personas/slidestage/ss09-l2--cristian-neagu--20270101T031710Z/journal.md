# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: skimmed problem.md table and the starter. Pure functions and level 1 look done. I'll refactor the timer scheduler to drive both axes and line moves first, keep stubs for home/stop/slip.
Expect: level 1 checks still green, maybe path starts working.
Feeling: confidence 2/5, fatigue 2/5. Lots of rules, want green checks fast.
Next: edit slidestage.c, run twin.

## Block 1, run 1 (~min 32)
Doing: replaced the single-axis timer ISR with a two-axis event scheduler; line moves use Bresenham spacing on the minor axis; homing/stop/slip still stubs.
Expect: level 1 checks and maybe path green; home/stop/slip red.
Result: run canceled at 430 s CPU — my busy-wait `k_busy_wait(50)` loop kept the emulator spinning. Switched to a semaphore given from the timer ISR.
Feeling: confidence 2/5, frustration 3/5.
BLOCK DONE

## Block 1 continued, run 2
Doing: sleep on move_sem instead of spinning.
Expect: run completes and I can see which checks are green.
Result: build, host-tests, trusted-inputs, run-completes pass; every run check failed because request 1 home has empty ss_home.
Feeling: confidence 3/5, less frustrated; emulator now finishes in 35 s CPU.
Next: implement ss_home (fast, back off, slow, debounce 5 ms) for x then y.
BLOCK DONE

## Block 2, run 3 (~min 67)
Doing: added ss_home with blocking sleeps: fast ramp to ~300 steps/s negative until switch closed on two samples, brake, back off positive until open +20 steps, brake, slow 100 steps/s until switch closed for two 10 ms samples. Also handles switch closed at start.
Expect: home check green, moves now run; stop and slip still red.
Result: home request answered at 3.21 s, but move request 2 stopped pulsing after 288 x steps with no answer and EN still high. Weird. Removed CNT=0 in ISR to match starter and rerunning.
Feeling: frustration 4/5; this hang is eating runs.
Run 4: still hangs, now after just 2 steps. Added printk in ISR: second ISR fires 1 us early, ARR underflows to 0, timer hangs. Fixed by clamping next-now to at least 2.
Run 5 result: 22/35! home, path, position, no-loss, enable, soft-limit, pause green. Remaining: slip/fault (R1,R3,R13), stop (R12), deadline (R8) caused by a bug: in emit I chained last_step[a] = last_dir[a] = now, so last_dir held a timestamp and every 1-step move waited 20 ms. Fixed that; removed debug prints.
Feeling: confidence 4/5, 22 points in the bag, stop and slip are the last chunk.
BLOCK DONE

## Block 3, run 6 (~min 100)
Doing: fixed last_dir bug; added per-axis emergency decel for STOP and mark mismatch; on mark mismatch at x>=578 with mark open, decel and wait for mark edge to learn slip, answer fault true position. Also check both axes decelerate.
Expect: stop and slip green, deadline green, maybe 35/35.
Result: 27/35. deadline and slip check pass. Two bugs: R3 off by one (slip read one step late due to reading mark in same ISR after STEP), and R1/R12 request 27 false fault at mark crossing for same reason (pin not updated yet in same ISR). Moved mark mismatch and slip-edge reads to the top of the ISR (before the next step).
Feeling: confidence 4/5, close.
Run 7: still 27/35, same two symptoms. Looks like the plant's GPIO read lags one step behind the last pulse: pin reflects pos - cur_dir. Adjusted mark expectation to (pos - cur_dir >= 578) and slip offset to pos - 579. Rerunning.
Run 8 result: 35/35 PASS! The one-step mark/GPIO lag explanation fixed R1, R3 and R12 together.
Feeling: confidence 5/5, relieved. The timer off-by-one (ARR underflow) and pin-read lag were the real time sinks; the rest was mostly copying the starter's pattern and one decel routine reused for stop and fault.
BLOCK DONE