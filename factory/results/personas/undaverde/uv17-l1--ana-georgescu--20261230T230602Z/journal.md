# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, renode/README.md, include/corridor.h, include/cfg.h, main.c and the starter files.
Notes: I've never used Renode (heard of it only). The harness looks like a Zephyr STM32F4 app; main() sets lamps all red and calls uv_control(cfg).
The requirements are clear enough: pure functions in seq.c/plan.c, plus a sleep-driven control loop. A few things look unusual for real hardware:
- R1 asks for both vehicle yellows lit together at start-up, while R2 says never MAIN and CROSS yellow together. I assume the checker exempts the start-up flash.
- R7 says one lamp per group except dark halves of start-up flashing / ped clearance, yet R1 says pedestrian lamps dark during the whole start-up flash. I'll follow R1 exactly.
- 300 ppm crystal only gives 18 ms drift over 60 s, right at the 20 ms cycle tolerance; sleeping on absolute deadlines is the only sane approach anyway.
- Calling k_sleep on absolute deadlines should be fine; no polling.
Implemented clearance_ms, offset_for_travel, corridor_phase, slew_ppm, seq_step, seq_aspects and a first control loop (start-up flash 1500 ms, all-red 500 ms, absolute-deadline six-phase cycle, debounced button pending counter, ped walk 300 ms + flashing clearance during CROSS). Going to run the native check first.

Note on pacing: the harness counted 167 typed lines on my first version and refused `check` until I got under 160; I compacted the formatting to 160. That cost the whole block 40 minutes. Native check: 8 cases, 0 failed.

## Block 1, run 1 (~min 40)
Changed: first complete control loop; pure functions pass native sample tests.
Expect: build + host-tests green; startup/phase/cycle checks likely green; pedestrian debounce and PED_WALK/PED_CLEAR timing unverified on the twin; maybe no-dark complains about start-up flash PED lamps dark.
Running the twin now.

Result: 15/18, all checks green except `pedestrian`. Startup, conflict-free, phase-order, min-green, cycle-split, no-dark all pass. Pure functions 67/67.
Pedestrian failure: controller 0 missed the press at ~23.955 s, controller 2 the one at 16.298 s, controller 3 at 17.671 s. Console shows controller 0 has presses ~1 s apart (22.955 s and 23.961 s). My loop consumes only one pending request per CROSS green, so the second press waits a whole extra cycle and misses the "within one cycle" limit. The first walk works (metrics show walk_dev 0.4 ms, clear_dev 0.4 ms), so debounce/timing are fine.
Next (block 2): serve queued requests back-to-back within the same CROSS green when there is room before MAIN green, with a short PED red gap between phases; keep deferring only when it would not fit. Also check fallback if cross green is short.
Feeling: confidence 4/5, frustration 2/5 — the failure is a real queueing bug, not a hardware mystery. The twin behaves like a normal emulator; one unrealistic point is R1 both yellows vs R2, but the checker accepts it.
BLOCK DONE

## Block 2, run 2 (~min 40)
Changed: control loop now serves another pending request inside the same CROSS green after a 100 ms PED red gap, as long as walk+clearance finishes at least 10 ms before MAIN green; otherwise it defers. Also added wake at the gap end.
Expect: pedestrian check green; all presses (including the close pair ~1 s apart on controller 0) get their own walk within one cycle.
Feeling: confidence 4/5, expect to pass but watch for ped walk detection around the red gap.

Result run 2: still 15/18, pedestrian fails on one controller only (controller 2, press at 19.765 s, 0 walks within 7025 ms). Metrics show walk/clear timing still good.
I see a boundary bug in my code: the inner loop checks the "start another walk" condition even when `now >= en`, i.e. at the last iteration where the CROSS green has just ended. So a pending press latched at the end of CROSS green can start a walk at the Y_CROSS boundary, and I also write PH_G_CROSS lamps once at that instant. R6 says the phase must begin during CROSS green. Adding `now < en` so a start only happens strictly inside CROSS green.
Expect run 3: pedestrian green.
Feeling: confidence 4/5, frustration 1/5 — classic off-by-one boundary at phase end, caught by the twin.

Result run 3 (seed 1563495581): 18/18, 11/11 checks, verdict pass. Pedestrian: walk after at most 0.978 cycles, walk off 0.40 ms, clearance off 0.20 ms.
Mentor notes for the kit:
- The twin itself felt predictable; sleeping on absolute deadlines worked (cycle off 1.8 ms, MAIN off 0.8 ms even with 300 ppm crystals).
- Spec ambiguity worth fixing: R1 requires both vehicle yellows lit together at start-up while R2 forbids MAIN+CROSS yellow together; R7's "one lamp per group" also conflicts with R1's "pedestrian lamps dark" during start-up flash unless the checker has a hidden exemption. Students will argue about it.
- The hardest part for students will be R6: debouncing the contact and realising that a second press can be queued while a walk is pending; serving only one ped phase per cycle fails the "within one cycle" rule when presses are ~1 s apart. Also the CROSS-green start boundary (`now < end`) matters.
- The 80-line pace with a hard 160-line cutoff is unusual for a lab; I hit the cutoff on my first write and had to compact formatting. Students typing a full control loop in one go will get blocked by `check`/`run-twin` if they cross 160 before running.
BLOCK DONE