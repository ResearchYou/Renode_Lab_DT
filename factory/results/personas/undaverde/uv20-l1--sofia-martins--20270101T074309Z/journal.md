# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the headers carefully. This is not MATLAB, so I write the formulas down first.

Formulas I derive (source: problem.md section 3):
- clearance: street time = width_mm / 1200 mm per s, bench runs 10x faster =>
  bench_ms = width_mm / 1.2 / 10 = width_mm / 12, rounded up = (width_mm + 11) / 12.
  Check: 7200 mm -> 600 bench ms; 9000 mm -> 750. Good.
- offset_for_travel: "2 ms before the travel time, modulo the cycle; 0 for 0" =>
  if travel==0 -> 0; else (travel - 2) mod cycle. Ambiguity: what if travel < 2? I take modulo.
  Check: 1854, cycle 6000 -> 1852.
- corridor_phase(corridor, offset, cycle) = (corridor - offset) mod cycle, so MAIN green
  starts at offset. Check: (12345 - 1200) mod 6000 = 11145 - 6000 = 5145.
- slew_ppm = clamp(-200 * phase_err_ms, -600, +600). The problem says "+/-600 ppm"
  but does not say if the limit itself is included; I take it included.

Ambiguities/undefined terms I note:
- R1 says flash "for 1000..2500 ms" - which value should I choose? Not specified; I guess
  any in range, e.g. 1500 ms. I will note this.
- R1 says "Then show all red ... for 300..800 ms" - again a free choice, e.g. 500 ms.
- R7 says "exactly one lamp of each of the three groups at every instant, except ...
  in the dark halves of the pedestrian clearance." So during the dark half of PED_CLEAR,
  I think BOTH ped lamps are off (red off and green off), because R6 says "(dark first,
  50 ms dark and 50 ms lit, red off)". I am fairly sure but will verify with run report.
- "all red (MAIN, CROSS and PED red)" appears in R1/R3, good.
- R6: two presses before same CROSS green get two phases in that green, with PED red
  between them. The second press is "more than one cycle old" at the next CROSS green,
  so phase 2 must also fit in the same CROSS green. This needs care in control.c later.
- "AR", "PED", "MAIN", "CROSS", "ppm", "CRC" etc.: AR defined in glossary; PED/MAIN/CROSS
  obvious from lamp names; ppm = parts per million (I know this from control).

Plan for this block: implement the pure functions in seq.c and plan.c, run `check`/sample
tests. Control loop next block.

Result: I wrote seq.c (clearance_ms, seq_step, seq_aspects) and plan.c, but when I
tried `check` it said the block had 68 typed lines, 8 over the 60-line allowance, so
the terminal refused to start. I reverted plan.c back to the starter stubs to fit
(57 typed lines; terminal says this block costs 38 minutes because I re-typed lines
while reverting). `check` then ran: tests 8 cases, 3 failed, all three failures are
the plan.c functions still being stubs (lines 17-19). All seq.c sample checks pass.
I did not realize reverting/rewriting lines would also be charged as typed lines - I
need to be more careful: write less per block, and don't rewrite the same lines twice.

Feeling: confidence 3/5 (seq seems right), frustration 2/5 (the typing rule caught me
by surprise, I did not know "rewritten" included re-typing a line I had just changed).

Next: put the three plan.c functions in (they are short), then write control.c.

## Block 2 (~min 38, ends 73)
Doing: implemented offset_for_travel, corridor_phase, slew_ppm in plan.c; started
control.c (struct, poll_button debounce 40 ms window on rising edges, phase_at
absolute schedule from t0, and first half of ped_step).
Result: `check` -> tests: 8 cases, 0 failed. The firmware control loop is not
complete yet (I stopped the file mid-function to stay within the block allowance;
the host check only builds the pure functions, so it passed).
Typing: 53 typed lines, terminal says block costs 35.3 minutes (plan functions
plus 46 lines of control.c). Next block I add the rest of ped_step and uv_control
(~57 lines).

Design notes to self (sources: problem.md R1-R7):
- startup: flash from boot for 1500 ms (50 lit / 50 dark, lit first), then all red
  500 ms, then t0 = boot + 2000 ms is first MAIN green. Both durations are inside
  the ranges (1000..2500, 300..800) - the statement leaves the choice free.
- cycle: absolute phase boundaries from t0, never relative, so cycle stays exact.
- pedestrian: debounce by accepting rising edges >=40 ms apart (bounce <=20 ms,
  close lasts 120 ms). Ped phase only starts in PH_G_CROSS, fits 300+clear before
  next MAIN green, PED red gap 50 ms between two phases. Sleep until next event
  (bounded at 20 ms for button polling) so lamp edges are on time.
- Clearance flash: dark first, (elapsed/50)%2==1 is lit; in dark half both ped
  lamps off (seq_aspects returns ped=0). I am still unsure whether the grader
  wants PED red lit or both off in the dark half; R6 says "red off", so off.

Feeling: confidence 4/5 for pure functions (sample checks pass; still unsure about
offset_for_travel when travel_ms < 2 and the exact +/-600 clamp edge, but likely
not tested), 3/5 for control logic not yet run. Frustration 2/5: the block typing
limit makes me leave a half-written file.

Next: append the rest of control.c, `check`, then `run-twin`.

## Block 3 (~min 73, ends ~113)
Doing: appended the rest of ped_step and uv_control to control.c. First attempt
put 107 typed lines in the block (terminal said 47 over allowance); I removed the
appended part again (deleting was free, count dropped back to 53), then added only
7 more lines to reach exactly 60. So control.c still stops in the middle of
ped_step's PED_WALK/PED_CLEAR branch.
Feeling: frustration 3/5 - the typing allowance is very tight when I replace a
file; I had to cut my change in half twice. Confidence 3/5.
Next: append the remaining ~50 lines (ped_step return + uv_control), run `check`
to see it build, then `run-twin`.

## Block 4 (run 1, ~min 78)
Doing: appended the rest of ped_step and the whole uv_control loop (50 lines).
Now the control loop: startup flash 1500 ms, all red 500 ms, then absolute-time
six-phase cycle; polls button every <=20 ms; debounces rising edges 40 ms apart;
starts pedestrian walk (300 ms) + flashing clearance (50 ms dark/50 lit, dark
first) only in PH_G_CROSS when it fits before next MAIN green; 50 ms PED red gap
between phases.
Expect: build succeeds, host-tests pass, startup/conflict/phase-order/min-green/
cycle-split/no-dark likely pass; pedestrian may fail on bounce/two-press timing.
Feeling: confidence 3/5, nervous about pedestrian cases and lamp tolerances.
Result: run 1 passed everything: 18/18 points, 11/11 checks, all four controllers.
Build ok, 67/67 host cases, flashing began 0.4 ms after boot, no conflicts,
yellow/all-red off by 0.40 ms, min green 2678.3 ms, MAIN green off by 1.00 ms,
cycle off by 2.20 ms, walk after at most 0.515 cycles, walk/clearance off by
0.40 ms. Busy 0.36 %. I am quite surprised it passed on the first full run.
The wording I was unsure about (dark half both ped lamps off; 1500/500 ms startup
choices; 40 ms debounce) all turned out fine.
Feeling: confidence 5/5, relief, happy that writing the equations first helped.
Next: the lab is complete; write feedback if asked.
BLOCK DONE

