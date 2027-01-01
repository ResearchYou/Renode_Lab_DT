# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading the problem carefully. It is unusual: the stage has no encoder, so the firmware must
never ask the rotor to accelerate or stop faster than it can follow. The numbers I wrote down:
step = 83/8 um = 10.375 um; start-stop speed 100 steps/s; top speed 1900 steps/s;
acceleration <= 20000 steps/s^2; pause 20 ms after a reversal; soft limit +/-25000 um.
For a move of D steps I confirmed the ideal time formula with D=1000:
ramp 90 steps up and 90 down, cruise 820 steps: t = 2*(1900-100)/20000 + 820/1900 = 0.18 + 0.431579 = 611579 us.

Abbreviations/terms I had to stop and look up: pulse, STEP/DIR/ENABLE, rotor, lost step, ramp,
cruise, trapezoid, soft limit, request/answer, reversal, ideal move, tick (1..10 us), bench,
harness, pure function, STAMP/END, RENODE (the emulator), virtual time, true position, REQ/ANS,
deadline, marker, home switch, bounce, debounce, back-off, reference mark, slip, fault, line
move, minor axis, stop request, fast approach, slow approach. Most are defined in "Terms".
Things that are NOT explained: the timer register names in the starter (TIM2, PSC, ARR, CNT,
CR1, SR, UIF, DIER, EGR, RCC->APB1ENR) and "NVIC"/"IRQ_CONNECT"; I only understand them from the
comments in slidestage.c. Also "tick" and "reversal" are okay.

The pure functions in ss_pure.c already look complete and match the examples E1-E4 (I checked a
few mentally: ss_um_to_steps(25000)=round(25000*8/83)=2410 rounded, yes). So the work is in
slidestage.c: second axis/line moves, homing, stop, slip fault. I will run the untouched starter
once to see the report format and what is green.

Expect: 11 points, build/host-tests/trusted-inputs/run-completes and level 1 checks green, the
level 2 checks red.

Result: exactly that. Score 11/37. Request 1 (home) was never answered, so everything after it
is judged as "could not be judged", and the run used the full 41 virtual seconds until the script
stopped it. The log says "request 1 (home, asked at 0.200000 s) was never answered". I also
looked at output/plan.txt: it shows init_x=213, init_y=258 steps, home_x=-26, home_y=-26,
mark_steps=578, slip_index=1, slip_us=80000, slip_steps=-5, and 25 requests. Requests 4 and 5 are
line=1 (both axes move), requests 25-27 are the stop ones (stop=accel/cruise/decel, all on x).

Feeling: focused, slightly overwhelmed by the number of new terms, but the plan helps.

Equations I wrote for the next block:
- rotation: step interval for acceleration a from speed v is dv/a; more exactly for the ramp
  the time from step k to k+1 is 2/(sqrt(v0^2+2ak)+sqrt(v0^2+2a(k+1))) which is what the pure
  function already does.
- braking from speed v at deceleration a: distance = (v^2-v0^2)/(2a) steps, time = (v-v0)/a.
- homing: fast speed must be >=250 steps/s; slow <=115 steps/s; pause after braking before reverse
  at least 20 ms because a reversal! I must remember the reversal pause also applies when backing
  off the home switch. Slow speed I will use SS_HOME_SLOW=100. Fast I will use maybe 400 steps/s
  with a ramp from 100, because braking from high speed overshoots the switch a lot.
- debounce: "closed without a break for 5 ms" means I must sample the pin more often than the
  bounce width (2 ms); waiting 5 ms after one reading could miss an open edge. I will poll in a
  1 ms/100 us loop for 5 ms while not stepping (the slow approach can pause between steps).
Next: rewrite slidestage.c for two axes, one shared timer interrupt, starting with a structure that
can hold both axes and the line/stop/slip state, then implement homing first.

## Block 2, start (~min 20)
Doing: before coding the homing I am rewriting the motion core in slidestage.c. I decided to keep
the speed in thousandths of a step/s (milli) and update it per step with
v_next = floor(sqrt(v^2 + 2*a)) for acceleration and sqrt(v^2 - 2*a) for deceleration, because
this is exactly the energy relation v1^2 - v0^2 = 2*a*k. For the interval between v and v_next I
use 2e9/(v+v_next) us, the same quantity as ss_interval_us. The 2*a term in milli units is
2*20000*1e6 = 4e10.

I am adding the globals for two positions, last direction/time per axis, motion mode, stop/fault
flags and a semaphore so the main thread sleeps while the timer interrupt steps. I also need a
local integer square root again (the one in ss_pure.c is static); 64-bit is enough because
(1900*1000)^2 is about 3.6e12.

Expect: not compiling yet, the file is mid-rewrite until the new ISR is in.
Feeling: nervous about editing a working file, but I will test with run-twin once the new pieces
are all there; the old level 1 checks are my safety net.
Result: added the new top of slidestage.c (two positions, last direction/time per axis, mode,
stop/fault flags, semaphore, local isqrt64). The old answer/step timer functions are still
below and refer to the old variables, so the file will not compile until I replace them.
Next: add the speed/interval helpers and the new stepping core.

## Block 3, start (~min 40)
Doing: adding the small helpers: interval from two milli speeds, v_up/v_dn using isqrt64,
arm() that writes ARR and starts TIM2 one-shot, and step_axis() that pulses one axis, updates
its position, last direction and last step time. I am also adding the move globals: moving/mdir
for the two axes, count/done, major/minor axes and the minor schedule index. The old answer/step
are removed. Decided against moving the two axes independently: one timer interrupt steps the
major axis along its trapezoid and, on the same ticks, the minor axis by a spread schedule
k_j = 1 + round((j-1)*(M-1)/(m-1)) for j=1..m, so both start at k=1 and end at k=M. The
maximum perpendicular error from this is about one step (I checked M=495,m=230 gives <=0.5),
under the 2.0 limit.
Expect: still mid-rewrite, timer_isr references names that changed.
Feeling: okay, the maths is clear; the C bookkeeping is the slow part.
Result: added the move globals and helpers answer_now, iv, v_up, v_dn, arm, step_axis and removed
the old single-axis answer/step.
Next: write the new timer_isr and the move finishing logic, including stop and slip checks.

## Block 4, start (~min 60)
Doing: replacing the old single-axis timer_isr with a dispatcher to move_tick/home_tick, adding
finish() (stops the timer, switches ENABLE off for active axes, stores status, wakes main) and
minor_due(), which advances the minor-axis spread schedule. I keep minor_k=1 for the first minor
step and compute the next key step from k_j = 1 + round(j*(M-1)/(m-1)).
Expect: still not building because move_tick/home_tick are only declared; next block I write
move_tick.
Feeling: writing the send/answer plumbing carefully because R1/R2 depend on answering once after
the last pulse.
Result: timer_isr now dispatches, finish() and minor_due() are in place. Still mid-rewrite.
Next: move_tick with the trapezoid phase, stop detection and slip/mark check.

## Block 5, start (~min 80)
Doing: writing move_tick. Each interrupt applies the prepared next speed, pulses medium-major
axis, optionally the minor axis via minor_due, checks the mark on x, checks take_stop, then
either finishes, brakes, or arms the next interval according to the shape phase (up < n_up,
cruise < n_up+n_cruise, else down). On a mark mismatch I set stopping+faulting; for a positive
move I wait for the mark to close and then slip_off = 578 - pos_x, for a negative move the mark
has just opened at true 577 so slip_off = 577 - pos_x. Braking uses v_dn until speed 100.
Expect: still cannot build (ss_move/ss_home old code, home_tick missing).
Feeling: this is the heart of the repair; worried about off-by-one at the mark and at braking.
Result: move_tick written (30 lines). It handles phase scheduling, STOP and mark mismatch.
Next: rewrite ss_move to set up both axes, reversal pause and wait on the semaphore; then homing.

## Block 6, start (~min 100)
Doing: rewriting ss_move for both axes. First check both soft limits (refused answers with the
position held and no pulse); convert absolute targets with ss_um_to_steps; if both deltas are
zero answer done at once. Pick the axis with more steps as major; the other is minor. For each
moving axis that reverses, compute the remaining 20 ms pause from its last pulse, sleep the
largest one, then set DIR and ENABLE. Compute the shape for count major steps, clear stop/fault
state, arm the first interval (v_up from V0M if the shape has a ramp, else V0M for a one-step
move), wait on the semaphore, and answer with result and true position.
Expect: still home_tick missing and ss_home empty; after homing is written I can build.
Feeling: I keep checking that a refused target sends no pulse and that a zero-delta move answers
within 1000 us; those are easy points to lose.
Result: ss_move rewritten for two axes, soft limits on both, reversal pause and semaphore wait.
Next: homing state machine in home_tick and ss_home.

## Block 7, start (~min 120)
Doing: adding homing states and ss_home. Phases: HP_FAST negative at 600 steps/s (ramp from
100), HP_BRAKE when the switch closes down to 100, HP_PAUSE 20 ms, HP_BACK positive at 300 until
the switch opens and 20 steps past it (decelerating), then HP_SLOW negative at 100. If the
switch is already closed at start, go to HP_BACK first ("back off fast to open") and then fast
normally. ss_home homes x then y in turn and answers done (0,0). home_axis waits the reversal
pause if the first homing direction opposes that axis's last pulse.
Expect: after home_tick is written I can finally build.
Feeling: the bounce/debounce is the part I understand least. My plan: in HP_SLOW, after each
step, if home is closed, stop stepping and busy-poll the pin for 5 ms; if it opens, restart
the 5 ms timer. This ends on the first closed step (true 0) and catches bounce edges.
Result: homing state variables, home_pause, home_go, home_axis and ss_home are added; home_tick
is still to write.
Next: finish home_tick and then build/run.

## Block 8, start (~min 140)
Doing: writing home_tick. In HP_FAST step negative and if the home pin reads closed switch to
HP_BRAKE decelerating to 100; accelerate towards 600 while open. HP_BRAKE decelerates to 100,
switches the axis off and pauses 20 ms before HP_BACK. HP_BACK steps positive, accelerates to
300, counts steps after the first open reading and after 20 starts braking to 100, then pauses
and goes to HP_FAST (if the switch was closed at start) or HP_SLOW. HP_SLOW steps negative at
100; on the first closed reading it stops stepping and polls the pin continuously for 5 ms,
restarting the 5 ms whenever it opens; then sets position 0 and finishes the axis.
Expect: the firmware should build now; homing checks may still fail on bounce or timing.
Feeling: cautiously hopeful; I will run the twin to see what the report says.
Result: it built and passed 37/37 (17/17 checks) on the first run, seed 1446924550. All the
level 2 checks (home, path, stop, slip, answers, position, reported, no-loss, enable, soft-limit,
pause, deadline, idle) are green. The run reached 7.4 s virtual time.
Feeling: very relieved, a bit surprised it worked first time. I double-checked my slip sign
confusion: for positive moves I wait for the mark to close and set slip_off = 578 - pos_x; for
negative moves the mark opens at true 577. The path schedule k_j with forced first/last step was
the part I was least sure of, and it stayed within 2.0 steps.
Next: the lab is passed, write feedback when asked.

BLOCK DONE