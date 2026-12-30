# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and headers. Notes/abbreviations I had to look up: "CRC" not in problem; "bench ms" defined as 10x faster than street; "all red" means MAIN, CROSS and PED red; "preempt" only in enum; PH_FAIL_FLASH and PH_WAIT_ALIGN not explained in the statement (guessing all-red/fail semantics).

Math before coding:
- clearance_ms: 1.2 m/s = 1200 mm/s on street; bench clock 10x -> 12000 mm/s = 12 mm/ms. t_bench = ceil(width_mm / 12). Check 9000/12 = 750. Good.
- offset_for_travel: 0 -> 0; else (travel - 2) mod cycle. Check (1854-2)=1852.
- corridor_phase: (corridor - offset) mod cycle. Check 12345-1200=11145; 11145 mod 6000=5145.
- slew_ppm: clamp(-200 * phase_err, -600, +600). Check err=2 -> -400.
- seq_step durations: main_ms, 300, 100, cross_ms, 300, 100; consume only on AR_MAIN->G_CROSS with pending=1.

Doing: wrote plan.c and seq.c pure functions first. The helper (`check`) said my block typing was too much (98 lines > 60 allowance), so I had to undo plan.c and shorten seq.c to fit (43 lines, block charged ~28.7 min instead of 20 because I typed over the 30-line pace).
Expect: `check` sample tests pass.
Result: `check`: 8 cases, 3 failed — all three failures are in plan.c (offset_for_travel, corridor_phase, slew_ppm), because I reverted it to the starter. seq.c tests passed.
Feeling: confidence 3/5, frustration 2/5. Annoying that the typing limit forced me to throw away correct work from plan.c; at least I know the formulas.
Next (block 2): re-type plan.c from my notes (shorter) and re-run `check`, then start control.c.

## Block 2, check (~min 45)
Doing: re-wrote plan.c from my equations (short lines to fit typing limit), wrote first version of control.c: startup 1500 ms yellow flash (50/50) + 500 ms all red; base time t0+2000; absolute phase schedule using seq_step; debounce button by accepting a rising edge only if >30 ms after the last accepted one (contact bounces <=20 ms); ped walk 300 ms then flashing clearance dark-first 50/50 from clearance_ms(width).
Expect: `check` 8/8; twin run should show startup/conflict/cycle; pedestrian uncertain (bounce and timing).
Result: `check`: 8 cases, 0 failed. Typing 48 lines this block (~32 min charged).
Feeling: confidence 3/5, nervous about R6 pedestrian and exact ms timing with 300 ppm clock error.
Next: run-twin to see the real checks.

## Block 2, run 1 (~min 60)
Doing: ran the twin after `check` passed.
Result: build, host-tests (67/67), trusted-inputs, startup, conflict-free, phase-order, min-green, cycle-split, run-completes and no-dark all PASS (15/18). FAIL pedestrian: "0 walks seen for the press at 22.777 s, limit one within 9436 ms" on controllers 0,1,3.
Reading results.json console: controller 0 has presses at 5.756 s, 21.812 s and 22.777 s (bounce edges within ~10 ms, debounce accepts one each). Both 21.812 and 22.777 fall before the same CROSS green at 24.069 s, so my code only consumed ONE request at PH_AR_MAIN->PH_G_CROSS and the other waited until the next CROSS green at 33.505 s — 10.7 s after the press, over the one-cycle limit 9436 ms.
Feeling: confidence 3/5, frustration 2/5. The rest works surprisingly well; the bug is my assumption of only one pedestrian phase per CROSS green (the statement only says a phase must begin during CROSS green and be over before MAIN green).
Next (block 3): serve queued requests sequentially inside the same CROSS green when there is enough time before MAIN green (and allow a request arriving during CROSS green to start then), with a short PED red gap between phases so two walks are not merged. Also need to double check red between walks.

## Block 3, run 2 (~min 73)
Doing: reordered loop so phase transitions happen before button handling; pending requests now start a walk during any PH_G_CROSS (not only at its start) if `(pe-now)+400 >= 300+clearance`, so the cycle's Y+AR 400 ms can hold the tail of clearance; after a clearance ends, PED red is shown for 50 ms (`hold_end`) before another queued walk may start; one walk per request (`pending--` when starting). Model check: with two presses before CROSS green, two walks fit: ~1117 ms each + 50 ms red = 2284 ms inside cross_ms=5839.
Expect: pedestrian check passes; watch that PED red gap does not count in clearance time.
Result: check 8/8 passed; typing 14 lines this block.
Next: run-twin.
Result: run-twin seed 72012767 — 18/18 points, 11/11 checks, verdict pass. Pedestrian: walk after at most 0.512 cycles (limit 1); walk off by 0.40 ms (limit 15); clearance off by 0.20 ms (limit 10). Cycle off by 2.00 ms, MAIN green off by 0.60 ms.
Feeling: confidence 5/5, relieved and happy. The main lesson was that "a press during a walk or its clearance is a new request" plus two presses before one CROSS green meant I had to serve two phases in one CROSS green; adding the PED red gap between them was important.
Next: session done; write feedback.json.

