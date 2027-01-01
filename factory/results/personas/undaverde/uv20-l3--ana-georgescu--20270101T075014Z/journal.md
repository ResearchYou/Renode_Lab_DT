# Journal of Ana Georgescu

## Block 1, start
Read problem.md once fully, then the four firmware files and corridor.h.
The level-2 loop is a 1 ms absolute-time loop with a disciplined corridor clock.
Notes: the seam is clean — seq_aspects already has PH_PREEMPT_G, frames are
filtered for address/CRC in bus_frame, and plan_decode is the only stub.
Realism notes for mentors so far: the "bench ms" x10 speed is fine, but the
existing cross_to_grid() silently cuts a CROSS green shorter than 1300 ms and
then lets MAIN start off-grid, which would be a real bug on a controller that
keeps running (in R9 terms). I'll fix that as part of making re-alignment safe.
Plan: (1) plan_decode; (2) PLAN -> pending plan, picked up only at AR_CROSS->G_MAIN
(or start-up before first green), with current green cut to minimum so the new
MAIN lands on the new grid inside two new cycles; (3) PREEMPT -> hold in
PH_PREEMPT_G, finish running ped and min green first, release -> yellow/AR and
WAIT_ALIGN if needed; (4) seq_aspects(PH_PREEMPT_G) must keep showing a running
ped clearance, otherwise R2/R6 break during a CROSS preemption.

## Block 1, check 1 (~min 20)
Doing: wrote plan_decode (type/len/main<cycle checks, big-endian fields,
cross = cycle - main - 800) and made PH_PREEMPT_G keep a running pedestrian
aspect. I first also wrote the whole control.c change, but `typing-left` said
204 typed lines against a 160 allowance, so I restored control.c to the
block-start copy (deleting is free) and will put the control changes in block 2.
Expect: host sample tests all pass.
Result: check: 10 cases, 0 failed. Compiles host side.
Feeling: confidence 4/5, slight annoyance at the typing counter — my first
control.c draft was ~185 lines on top of the other edits; I will write it more
compactly in block 2. Realism note: a real engineer would just edit and not be
stopped mid-keystroke, and the block allowance is measured from the block-start
snapshot, so reverting cost nothing but time.
Next: implement plan change + preemption in control.c in one compact pass, then
run the twin.

## Block 2, run 1 (~min 50)
Doing: wrote the compact control.c change (121 typed lines, within the 160
allowance, but over the 80-line pace so this block costs 30.2 min).
- PLAN is latched in pending_plan; adopted at a cycle boundary. While pending,
  MAIN green is cut at CUT_GREEN_MS=1000 and CROSS green is sized to land its
  yellow+all-red on a grid point of the new plan, or WAIT_ALIGN if already
  past the boundary. Pedestrian running during a plan change pushes the grid
  target out so clearance still finishes before MAIN.
- PREEMPT: commanded group goes to PH_PREEMPT_G (holding an existing green with
  keep_start so min-green includes time already served); otherwise the other
  green finishes min green + any running ped, then yellow/all-red reach the
  commanded green. On RELEASE, min green and any running ped finish, then
  yellow/all-red; need_align forces WAIT_ALIGN if the next MAIN is not on grid.
- seq_aspects PH_PREEMPT_G for CROSS keeps the running ped aspect.
- cross_to_grid now skips a whole cycle instead of returning an off-grid 1300.
Expect: host tests still pass (they did); twin should build and run; risk areas:
plan-change timing with new small cycles, preemption ped merge, and CROSS
release returning to grid in two cycles.
Feeling: confidence 3.5/5 in the logic, 4/5 in the plumbing. Realism note for
mentors: the 30.2 min charge for 121 edited lines is surprising; a diff/line
counter is not how long a senior engineer actually takes to write 120 lines.
Next: run-twin.

## Block 2, run 1 result (~min 50)
Result: build PASS, host pure functions 85/85 PASS, run reaches 90 s (busy ~1.5 %
per controller), 18/19 checks, 38/39 points. plan-change PASS (new plan after
0.256 of the allowed two cycles), preemption PASS (commanded green after 786 ms,
back on grid after 0.584 of two cycles). Only FAIL: minimum green, controller 2,
green lasted 999.6 ms at 44.062 s — my CUT_GREEN_MS=1000 is exact to the tick
and the measured lamp edge came out 0.4 ms short. Realism note: on a real signal
controller you would never program a cut green at exactly the legal minimum
either; 100 ms margin is normal.
Feeling: confidence 4/5, annoyance at my own exact-boundary choice, but good
that everything else including plan-change and preemption passed first try.
Next: set CUT_GREEN_MS to 1100 (1 line) and run again.

## Block 2, run 2 (~min 52)
Doing: CUT_GREEN_MS 1000 -> 1100 so a cut green keeps 100 ms margin over R4.
Expect: min-green green; plan-change and preemption still inside their limits.

## Block 2, run 2 result (~min 55)
Result: 39/39 points, 19/19 checks, 17/17 task checks, verdict PASS.
- min-green PASS: shortest green 1099.6 ms (limit 1000).
- plan-change PASS: new plan after 0.679 of two cycles (limit 1).
- preemption PASS: commanded green after 560 ms (limit 2500); back after 0.506
  of two cycles (limit 1).
- cycle split off 5.00 ms (limit 20), grid off 1.20 ms (limit 5).
- CPU busy ~1.5 % per controller, run reached 90 s.
Mentor notes:
- What students will struggle with: the seam between the ped state machine and
  preemption (a CROSS preempt has to keep displaying walk/clearance — the
  provided PH_PREEMPT_G aspect alone hides it), and the exact-minimum cut green
  (1000 ms reads fine but measures 999.6 ms; use margin).
- Realism issue in starter: cross_to_grid() returns CUT_GREEN_MS when the next
  grid point is too close, which puts the following MAIN green off-grid and
  never catches up; fixed by skipping to the next grid point (+cycle) and
  checking alignment after preemption/plan change.
- Realism issue in harness: the typing counter charges 30 min for a 121-line
  diff; the twin run itself then counts inside that same block.
- Minor API note: seq_aspects's ped_clear_ms parameter is unused; clearance
  timing lives in control.c.
Feeling: satisfied; 39/39 after two runs. Confidence 5/5 in the solution.
BLOCK DONE

