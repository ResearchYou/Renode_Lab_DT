# Journal of Ana Georgescu

## Block 1 (~min 0-40)
Read problem.md fully once, skimmed headers, main.c, seq.c/plan.c/control.c, tests.
Plan: implement the pure functions, then a non-blocking event loop for startup/cycle/ped.
Did: wrote seq.c (clearance, seq_step, seq_aspects) and control.c (startup flash 1500 ms,
all-red 500 ms, phase schedule driven by seq_step with 300/100 ms yellow/all-red, ped walk
300 ms + flashing clearance, debounced button edges). Plan.c arithmetic was written then
reverted to starter to stay inside the block typing allowance; will redo in block 2.
Check: 8 pure cases, only the 3 plan.c ones red (expected). seq cases green.
Notes for mentors: the typing allowance counts rewritten lines aggressively; an expert
rewriting all three starter files in one block can hit 160 lines even with tight code.
Hardware/API observations: uv_sleep_until_ms uses k_uptime_get (0.5 ms tick); button ISR
delivers every bounce edge with timestamp, so software debounce by 40 ms stable release is
needed. Using nominal absolute phase boundaries so tick rounding doesn't accumulate.
Feeling: confidence 4/5, frustration 2/5 (block budget, not the problem).
Next: implement plan.c, run twin.
BLOCK DONE

## Block 2, run 1 (~min 42)
Doing: restored plan.c (offset -2 mod cycle, corridor phase, slew clamp).
Expect: host sample tests all green; twin should exercise startup, cycle, peds.
Result: check 8/8 green. Starting run-twin.
Feeling: confidence 4/5.
Next: read report.

## Block 2, run 1 result (~min 48)
Result: 18/18, all 11 checks green on first twin run. Startup flash began 0.4 ms after
boot; cycle error 2.01 ms; MAIN green error 0.60 ms; worst ped walk latency 0.419 cycles;
clearance/yellow/all-red within 0.6 ms. Simulation 60 s virtual, 62 s CPU (budget 220).
Passed; session done.
Mentor notes (realism / teaching):
- Software debounce (40 ms stable release) was needed because every bounce edge is queued
  with timestamps; a naive "count rising edges" would over-count one press.
- Using nominal absolute phase deadlines avoids 0.5 ms tick rounding accumulating into the
  20 ms cycle budget.
- The host tests only sample a few cases; hidden tests check all phases/aspects, including
  the PED dark half and the flash phases.
- Level 1 starter is sound; main.c's edge ring (64) could overflow under heavy bounce
  without periodic draining, so draining at least every 100 ms is advisable.
- Renode clock/real-time split is clear once you notice 1.2 m/s -> /12 mm per bench ms.
Feeling: satisfied, 5/5 confidence; problem is realistic embedded state-machine work.
BLOCK DONE

