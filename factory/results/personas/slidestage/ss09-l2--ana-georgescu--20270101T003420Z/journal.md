# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, all of it, plus renode/README.md, ss.h, slidestage.c, ss_pure.c, ss_bench.c, main.c, test_pure.c.
Notes for mentors:
- The pure functions are already correct for level 1; nothing to do there.
- The starter is a clean single-axis timer-ISR stepper driver. Level 2 needs a second axis with DDA line scheduling, braking to <=100 steps/s on stop/fault, homing with fast/backoff/slow/debounce, and mark-compare for the slip.
- Realism: the "mark" and home-switch bounce are clean models; the rotor limits are a simple speed/accel check (measured over 20 ms), so a thread per step would also pass but a timer ISR matches the hardware.
- Plan: rewrite slidestage.c around a small per-axis motion state machine: profile intervals for major/minor line steps, a shared decel routine for STOP and slip, home phases x then y, 1 ms STOP polling, 20 us switch polling during homing, answer from ISR.
Doing: starting implementation. I will add it in chunks to keep the block's typed lines reasonable.
Result: Wrote the level-2 skeleton of slidestage.c: axis state, mark mismatch check, braking profiles for stop/fault/homing abort. Still missing enable/answer helpers, the ISR, move/home start. Typing hit the 160-line allowance, so I parked three small helpers to add next block (block costs 40 min).
Feeling: confidence 3/5, frustration 2/5. The arithmetic for the line and the brake looks clean; the typing budget is the annoying part. Realism: STOP is polled at 500 us and homing switches at 20 us, which matches the 20 us model quantum.
Next: ISR state machine, move/home entry points.

## Block 2, code (~min 40)
Doing: added the mark check, brake setup, move_tick and brake_tick, timer dispatch. Line moves use a rounded proportional schedule with first and last minor step at the first/last major step, so the path error is under 1.5 steps. Braking for a stopped line uses the major profile's remaining speed and the minor axis's scaled speed.
Result: 157 typed lines this block; still need homing ISR and ss_move/ss_home/ss_start, then compile.
Feeling: confidence 3/5, frustration 3/5 (typing budget again, but close). The minor-axis brake estimate is the riskiest part; I expect a test run to show if the rotor complains.
Next: homing state machine and entry points.

## Block 3, code (~min 79)
Doing: wrote home_begin/home_tick (fast, backoff, slow with 20 us switch polling and 3/5 ms debounce), ss_move with reversal pause and line DDA, ss_start. Hit the 160-line allowance and parked enable_ax, true_pos, slip_init/sample, finish_brake, five prototypes and ss_home for the next block.
Result: code still not compiling (parked helpers). 40 minutes charged again.
Feeling: confidence 3/5, frustration 3/5. Homing reversal pauses are handled with a delay phase, slow approach is a constant 100 steps/s stream, debounce 20 us poll.
Next: restore parked helpers, compile with check, then first twin run.

## Block 4, run 1 (~min 119)
Doing: restored enable_ax/true_pos/slip_init/slip_sample/finish_brake/ss_start/ss_home. `check` passes 24/24 pure cases; note `check` only compiles the host tests, not the Zephyr firmware.
Expect: build should pass; first run likely exposes a bug (minor-axis brake estimate, mark timing, or homing bounce/speed). Let's see.
Feeling: confidence 3/5, curiosity 4/5.
Next: run-twin.

## Block 4, runs 2-4 (~min 119)
Run 1 (build): missing prototypes move_tick/brake_tick. Fixed.
Run 2: home request unanswered because home_begin only wrote ARR and never enabled TIM2. Fixed in ss_home.
Run 3: home stepped 12 times then stalled; first interval 5881 us instead of 6180. Root causes: chained 20 us poll chunks lost ~1 us per chunk (ARR=us-1), and the timer wraps at ARR not ARR+1 in this model. Changed rearm to ARR=us. Result: 30/35, 14/16 checks.
Remaining: R4 lost x speed during slip braking (2 lost), R3 fault answer off by one step because of that lost pulse. Chunking normal moves/brakes at 500 us produced a stray short interval during brake due to poll remainders. Changed moves and braking to arm the exact interval (no poll chunks); homing keeps 20 us polling. STOP is checked at the next step event (before firing it), which should still satisfy the stop distance. Did not get to run the twin because of the 4-runs-per-block limit.
Feeling: confidence 4/5. Realism note for mentors: the timer ARR off-by-one and the poll-chunk trap cost most of the time; real students will hit the same.
Next: run-twin, expect 35/35 or one stop timing issue.

## Block 5, runs 5-8 (~min 139)
Run 5: 30/35, still one lost speed pulse in slip braking; fixed by firing the due step at the STOP/fault tick before braking instead of skipping it (no sudden gap).
Run 6: 32/35, R3 green, one lost pulse left during slip braking. Added temporary printk in brake_tick to inspect waits.
Run 7: debug run showed the timer fired a spurious early pulse when a two-axis brake scheduled a tiny remainder (e.g. 36 us) and the ISR/timer re-arm raced. Removed debug, clamped the re-arm in brake_tick to at least 100 us.
Run 8: 35/35, all 16 checks green. ANS positions, path, deadlines, homing, stop, slip, no-loss all pass.
Mentor notes for the lab:
- The hardest traps are mechanical, not conceptual: TIM2 ARR = us-1 loses ~1 us per chained poll chunk, and a two-axis brake produces tiny re-arm remainders that need a floor. Students will lose hours to these.
- `check` only compiles/runs the host pure suite; it does not compile the Zephyr firmware, so a missing prototype only shows after a full run-twin (worth saying in the brief).
- The pure functions are already complete in the starter, so level 2 is almost entirely in slidestage.c; that matches the stated 9/35 starting score.
- Realism: the plant models speed/accel over a window and switch bounce cleanly; the 20 us quantum is fine for 2 ms bounce and 5 ms debounce at 100 steps/s. Real hardware would add resonance and a much less deterministic home edge, so 2-step repeatability is optimistic but acceptable for a bench.
- The reference mark can only detect a slip near the threshold; here the drawn slip is before the crossing, so comparing commanded x with the mark works as intended.
Feeling: satisfaction 5/5, effort high but fair. Session complete: 35/35.

