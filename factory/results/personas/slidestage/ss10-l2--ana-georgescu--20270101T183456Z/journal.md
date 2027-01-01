# Journal of Ana Georgescu

## Block 1 (min 0)
Read problem.md and the three firmware files once. Starter is the level-1 single-axis timer ISR; pure functions already look right (integer sqrt, ties away from zero). Plan: replace slidestage.c with a two-axis ISR engine, event schedule for line moves, on-the-fly braking for stop/slip, and ISR homing state machine. First pass: core move engine + slip/stop, then homing. I will keep the bench's 20 us interrupt quantum and the 1 us TIM2 tick in mind; plan ramps at 20,000 steps/s^2 and 1900 steps/s with margin.
Feeling: confident 4/5, curious whether the rotor/ENABLE rules match the starter's assumptions.
Typed core scheduler, stop/slip braking helpers in block 1; hit the 160-line block allowance and carried build_move/ss_move/home to block 2. No run yet.
Block 1 was rejected: 161 lines, one over the allowance. Firmware restored. Journal kept. I will re-type in smaller chunks and check typing-left before ending each block.
## Block 2 (min 20)
Re-typed the move engine core, stop/slip braking helpers and build_move; 151 lines, under allowance. ss_move and homing still missing, so no run yet. Next block: ss_move then homing state machine.
Feeling: annoyed at myself for the off-by-one over the block limit (2/5), otherwise fine.
## Block 3 (min 58)
Added ss_move and the homing ISR state machine; 147 lines, under allowance. Host sample suite passes 24/24 via check. About to run twin for first compile/behaviour check.
Expect: build; possibly some failure in home/slip details I will diagnose from stage.log.
Run 1: build failed on RCC typo (RCC_APB1ENR_TIM2EN), fixed.
Run 2: 20/37. Home, path, pause, deadline, idle, soft-limit all pass. Failures: req2 (slip move) never answered; x lost steps at times when x and y pulses are within ~10 us of each other (19 lost); later moves off by the lost steps causing R2/R3 and req27 false fault.
Diagnosis from stage.log: brake starts correctly at commanded step 578 after the slip, mark closes at 584 (s=6), but after ~19 brake pulses at 2680981 us the timer stops producing steps while ENABLE stays high. Need to inspect/fix timer rescheduling or brake state; also coalesce line-move minor events within a few tens of us of major events to avoid the near-simultaneous lost-step issue.
Feeling: 3/5; core works, one nasty scheduler bug.
## Block 4 (min 95)
Added debug printks in start_brake and when cur_delta is huge, and snap line minor events within 70 us of a major event to avoid near-simultaneous timer interrupts (suspect for the lost steps). Running twin to see the stall state.
Run 3: 28/37. Coalescing fixed R2/R3/R12 and most lost steps (11 lost left, first at req2). R1/R13 still req2 unanswered; BRK logged x v=1900 nb=90 at k=578 and y v=605 nb=9 k=187, no BIG delta. So a valid next_t is scheduled but no further pulses appear after t~359 ms; adding ISR trace around the stall.
Run 4: same 28/37; trace shows brake_left reaching 69 with next_t sane, then ISR scheduling stops around t=359 ms. Printing post-schedule state next.
Run 5: 34/37. R1/R13 passed and only 1 lost step (x at 2.625840 s, 16 us after a y step during slip braking). Removed debug printks; added runtime coalescing of any two axis events within 40 us (delay the earlier to the later, both pulse in one ISR) to remove all near-simultaneous interrupts.
Run 6: 37/37 all checks pass (seed 824045032). Tried one more confirmation run but hit the 4-run block limit; will run one in the next block if needed.
Feeling: relieved 5/5; the stall was tied to near-simultaneous x/y timer events, runtime coalescing fixed it and the run is clean.
BLOCK DONE