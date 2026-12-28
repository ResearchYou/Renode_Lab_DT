# What the spec should say differently after qt07

This one file replaces `SPEC-DELTA-qt02.md`, `-qt03.md`, `-qt04.md` and `-qt06.md`: rows 1 to 24
are qt04's that still hold (updated where qt06 or qt07 moved a number), rows 25 to 30 are
qt06's and rows 31 to 38 are qt07's. Sentences
to replace in `factory/plans/tickless/SPEC.md` (hub). Numbers: `MEASUREMENTS.md`. The tree's
`trusted/model/meter.py` is the hub's `l2/` copy at `a6c3be5a`, repaired from the twin in qt06;
level 1 is unmoved.

1. Status line, "no reference, no level 2 draw and no mutant patch has run yet" ->
   "both references pass on the images of record qt07-l1 and qt07-l2 (20 seeds a level,
   qt07-margins-l1/-l2), every row of section 6 and L2-SUBJECT section 3 has flown at both
   seeds on them (qt07-matrix-*), and all eight accepted alternatives pass at seeds 1 and 2.
   Level 2 adds the deferred answer (R14, deferred-deadline; total 29 points with
   trusted-inputs)."
2. Section 1, table and "with 20 %" rows (132 / 15) -> "Measured on the references: 92 typed lines
   at level 1; 70 at level 2 from the qt06 starter (app.c 46, meter_pure.c 23, app.conf 1;
   the level 2 starter now has the two pure-function stubs)."
3. Section 6, row 6, "`k_sleep(period)` after the read" -> add: "A `k_timer` restarted with a
   relative period from the woken thread is not this mutant: the kernel takes the added tick off,
   the grid holds and every check passes (qt02-d6-rel). It is an accepted alternative."
4. Section 8, "Renode wall | 7.0 s tickless, 9.6 to 9.7 s ticking (level 1 draw, smoke firmware)"
   -> "7 s tickless, 9 s ticking; a whole graded evaluation 24 s (L2) and 27 s (L1) (qt03-rows)".
5. Section 9, "Still assumed", row "the given start" -> measured: 2 to 4 us (qt02-q1).
6. Section 9, row "level 2 draws, the period command, `BWIN` windows, `OVF`" -> flown
   (qt02-d5-l2; `OVF` by the starter, qt02-d6-rest).
7. Section 9, row "the second, empty read": "3 us after the first" -> "4 us" (qt01-cost2).
8. Section 9, row "a real answer" -> 2881 ticking, 3133 tickless; 22 to 23 us to the first byte
   (qt06 twin immediate answer worst 27 us, model 21 us).
9. Section 9, row "a parked `main` ..." -> at level 1 it passes every check on seed 1
   (qt02-parked1); level 2 not flown.
10. Section 9, "A question for build step 2" and its measurement paragraph -> "No. Renode reports
    `for (;;);` as waiting for an interrupt (199 of 300 samples, as the sleeping firmware), so the
    state does not separate them (qt02-q1, qt02-parked1)."
11. "Margins" table: add the twin's worst values of `MEASUREMENTS.md`; note the single read 550 us
    late (tickless, one tick), which the model (83 us) does not produce. qt07 level 2 on qt07-l2
    (qt07-margins-l2, 20 seeds): deferred answer after t worst 793 us of 1600 us (50.4 %), idle
    worst 5024/s of 18 000 (72.1 %), grid late 546 us (seed 8, one tick late), answer latency 27
    us, edge cost 263 (94.7 %), processor seconds 7.6 / 8.5 / 9.0 of 30 s. Level 1 on qt07-l1
    is unchanged from qt04: worst idle 308 092/s (48.6 %), grid early 297 us (50.5 %). See
    MEASUREMENTS.md for the flown rows.
12. Section 5, "A red host suite ends the run before Renode" with the starter passing `run-completes`
    (decision 4, gate item f) -> the graded untouched starter of either level passes `build` and
    `trusted-inputs` only: its host suite is red, so no run is flown (qt03-rows, `graded-starter`).
13. Section 6, level 2 starter: it passes `pulse-cost` (level 1's reference reads each pulse in the
    interrupt). Its failures are `host-tests`, `idle-cost`, `period-change`.
14. Section 4, row "burst", add: "3 or 4 times a run the peer raises two or three pulses at one
    instant, one of them inside a quiet stretch (the quiet window is cut around it)". Without it
    `count_once_per_interrupt` passed seed 1 (qt03); with it `pulse-count` catches it on 300 model seeds
    a level and on the twin at seeds 1 and 2.
15. Section 8, "Whole evaluation | about 40 s" -> 27 s (L1), 24 s (L2); the build is 16 of them.
16. Section 5, processor budget, "90 s stays the estimate" -> 50 s at both levels, at least 3
    times the reference's most on the images: qt07's first margins runs had 12.131 s at level 1
    of 40 s (2.95 times) and 11.265 s at level 2 of 30 s (2.66 times), so the budget rose to 50 s
    at both levels (3.7 and 4.4 times the most on the qt07b images) and the images of record are
    qt07c-l1/-l2 built with it.
17. Section 5, "about 75 wall s a virtual second of spin" -> with the cap raised a `k_yield` spinner
    reaches 1.1 virtual s in 40 wall s (L1) and 0.8 s in 30 (L2).
18. Section 9, "Second risk: level 2 is small" -> of three inherited traits only a 5 ms housekeeping
    thread is punished (by `idle-cost`, level 2); a semaphore a pulse and an answer delayed one tick
    pass both levels (MEASUREMENTS.md). qt06 gives level 2 a second subject (R14 deferred-deadline):
    the short correct design `defer_relative_work` is 67 typed lines (`pace.py`, app.c 43,
    meter_pure.c 23, app.conf 1) and passes seeds 1 and 2; whether that is still a level is the
    next persona round's question.
19. Section 7, `app.conf`: a comment of the form `# CONFIG_X is not set` is refused too (Kconfig
    reads it as `=n`), and the grader writes the file itself from the accepted lines.
20. Section 5 gate items (d), "No `__arm__` in any patch" -> one on-target mutant a level holds its
    fault under `__arm__` (`nonce_ignored_on_target`, `change_loses_a_point_on_target`).
21. Section 6, add the row `polled_flag` (`while (!flag) {}`): fails as `yield_poller` does, cut at 0.1 s.
22. Section 6, level 2 rows `msleep1_poller`, `flag_checked_every_1ms`, `print_in_idle_loop`: also
    `temp-grid` and `period-change` (the twin's tickless clock falls behind, about 400 us a second,
    qt04-why-l2). Section 9 should carry it: a level 2 design that wakes every millisecond loses the grid.
23. Section 5 gate item (h), counted limits -> their five solutions are the accepted alternatives of the
    tree (`reference/alternatives-l*/`), written by the builder, not by personas.
24. Section 6, accepted alternatives: six a level are C and pass (two seeds); `tickless_at_level_1` is not
    possible (level 1 takes no `app.conf`); `rearm_one_shot_to_next_point` and the heartbeats have not
    flown. qt07 carries all eight level 2 alternatives, each answering command 3 in its own way
    and passing at seeds 1 and 2: the five older ones (`workqueue_and_msgq`,
    `poll_thread_on_semaphores_k_poll`, `thread_per_source`, `timer_restarted_relative`,
    `answer_in_the_interrupt`) and qt06's `one_thread_k_event_abs_sleep`, `defer_one_tick_pad`
    and `defer_relative_work`.

25. Model from the twin (D2, every repair listed): (a) `DEFER_WAKE_US = 0.0` replaces the
    `grid_late_us` 14 us added to a deferred wake; old effective wake+answer 14 + 21 = 35 us,
    new 0 + 21 = 21 us, from qt06-ref20 F1 (least 20, median 21, most 23 us after the due tick
    over 40 answers; the reference defer offset becomes 787..790 us, model 787.3..789.4);
    `defer_one_tick_pad` becomes 287.2..288.4 us, matching F2's twin 284..289 us. (b)
    `POLL_WAKE_INSTR` 1331 -> 1453, from qt06-variants F3 (twin quiet-window idle 19 939/s and
    20 280/s; model after the repair 18 602/s and 19 103/s at 1331, 19 961/s and 20 596/s at
    1453); `defer_poll_1ms` resigns from 29 566/s to the measured order. (c) The poll wrong row
    counts each due from its own parse tick and wakes on the kernel tick grid (three ticks per
    `k_msleep(1)`, a frame parsed at the next wake), not from the time the previous poll
    answered: old `defer_max` 180 563 / 124 563 us, new 3288 / 2788 / 2288 us on seeds 1, 2, 5,
    twin 3486 / 2983 / 2459 us. Consequence: `defer_poll_1ms` is caught 1.000 by
    `deferred-deadline` on both bases, but `idle-cost` catches 0.500 (base 1) and 0.520 (base
    50001), not 1.000; on twin seed 5 (qt06-poll5) idle is 17 211/s and the only failed check is
    `deferred-deadline` (859 us after t + w). Study rerun at 200 seeds each base: reference
    passes 1.000; deferred worst 789.4 / 789.1 us (50.7 %), idle worst 5154.0 / 4976.4 (71.4 /
    72.4 %); every other row keeps its shares.
26. Plan and validator (D3): `gen_plan.py`, `judge.py` and `grade.py` needed no edit: the
    draw's `p.reqs` already carries the two command-3 frames and `gen_plan.drawn` writes every
    frame; `judge.checks_of` reads `meter.CHECKS_L2` (now with `deferred-deadline`) and
    `plan_from_text` parses command 3 through `meter.parse_request`; `grade.py` uses
    `table.run_checks`, and `table.py` adds `Row("deferred-deadline", "functional", 3, 2, ...)`
    after `answer-deadline` (level 2 total 28 plus `trusted-inputs`, 29 in `table.py`;
    `scenario.yaml` lists it). `MeterPeer.cs` is unchanged: it sends any `req` bytes and logs
    `REQ`/`ANS`. `tests/test_defer_plan.py` checks the five guarantees on 1000 generated level 2
    plan texts: two defer frames 1000, phase 250 us 1000, no frame overlap 1000, windows overlap
    1000, both pending at the quiet request 1000, both windows end before the burst 1000.
27. Pure functions and host suite (D4): level 2's `meter.h` declares `METER_CMD_DEFER`,
    `METER_DEFER_MAX 4`, `struct meter_defer { uint16_t nonce; int64_t due; }`,
    `meter_defer_insert` and `meter_defer_take`; `test_pure.c` adds a command-3 parse case and
    14 queue cases (23 -> 38; the starter passes 23 of 38, red on grid_change 3 and the new
    parse/queue 12; the reference 38 of 38). The image host suite adds command 3 and the two
    calls: 44 cases at level 1, 74 at level 2; the starter is red on 25 of 74 (grid_change 9,
    parse defer 3 and 13 queue cases; 49 pass), the reference 74 of 74. The level 2 starter is
    level 1's reference plus the two compiling stubs (return `n`, return `false`); nothing of
    the answer is in it.
28. Reference and alternatives (D5, D6): the reference is the s3 sketch with a two-tick pad;
    typed lines 70 from the level 2 starter (app.conf 1, app.c 46, meter_pure.c 23).
    `defer_relative_work` 67 (1, 43, 23), `defer_one_tick_pad` 70 (1, 46, 23),
    `one_thread_k_event_abs_sleep` 64 (1, 40, 23). Pad 0 (`defer_no_tick_pad`) fails only
    `deferred-deadline`, early by 214 / 212 us at seeds 1 and 2; the starter flown with
    `QT_RUN_ANYWAY=1` fails `host-tests` and the model's six run checks at both seeds.
29. The twin's D7 facts: F1 wake+answer 20/21/23 us after the due tick (qt06-ref20) against
    the model's old 14 + 21 = 35 us; F2 relative timeout 284..286 us after tr + t
    (qt06-variants, none negative) against `defer_one_tick_pad` 287..288 us; F3 poll idle
    19 939 / 20 280 / 17 211 instr/s on seeds 1, 2, 5 against the old model 29 566 / 27 106
    (qt06-variants, qt06-poll5). Constants moved: `DEFER_WAKE_US` 14 -> 0 (was `grid_late_us`
    on the deferred path) and `POLL_WAKE_INSTR` 1331 -> 1453.
30. Image, statements, mutants (D8): qt06's trial image `qt06-l2` was
    `sha256:8a273e235d03e45324089f87830be2eb2df06943ff165f5d3be4613a575d7921`, 9269 MB `du -sxm /`;
    qt07 replaces it (row 31). Statements, hints, mutation rows and the five alternatives were
    owed to qt07 and are done (rows 32 to 36). The tree's `.git-credentials` was not opened,
    printed or changed and is in no image.

31. Images of record (qt07, D7): `renode-lab/quiettick:qt07-l1` digest
    `sha256:bebaeb9792c8446b4adb910d72423bbf36d7faad64c2dd8fce64544163f4bcf0` and
    `qt07-l2` digest `sha256:756fe1ad43e5897ac331ef6539604dcca24b18672899a724df079be77229c3cb`,
    both from the one clean commit `9d96d40c`. The level 1 image is rebuilt from that commit and
    level 1's files are unchanged (row 37).
32. Level 2 statement (`levels/2/problem/problem.md`): defines burst, quiet window and tickless
    kernel; states requirement R14 and the window `[tr + t, tr + t + 1600 us]`, the frame
    `7E 03 t_lo t_hi nonce_lo nonce_hi CRC8` and its answer, two overlapping pending requests,
    that grid/period/pulses/ordinary requests continue meanwhile, the two pure functions with
    their worked examples, the clock facts (tick 500 us, the last byte falls anywhere in a
    tick, a timeout to tick N fires when tick N begins), the reading order with
    `deferred-deadline` after `answer-deadline`, and one early and one late failure text. It
    gives no pad recipe and quotes neither drift nor wake cost. `docs/hints-l2.md` has twelve
    `## Hint N` hints; the seventh (subject hint 3) carries the two-tick pad.
33. Level 2 rows (D2): all 32 older rows rebased on the new reference (`answer(frame)` and
    `arm_timer()`); 8 new rows (`defer_answers_immediately`, `defer_no_tick_pad`,
    `defer_early_half`, `defer_late_past_window`, `defer_poll_1ms`, `defer_blocks_other`,
    `defer_single_slot`, `defer_ignores_cmd3`) and `defer_ignores_cmd3_on_target` under
    `#ifdef __arm__` in `meter_parse_request`. `defer_ignores_cmd3` names `host-tests`;
    `defer_poll_1ms` is `always=deferred-deadline sometimes=idle-cost` (D2), no limit moved.
    All 41 patches, 8 alternatives and the reference compiled in one pod (`qt07-precompile`).
34. EXPECTED level 2 written anew from the model at seeds 1 and 2 and committed (`879a5e8d`)
    before the rows flew, with the red-team rows naming `deferred-deadline`; the compare and
    any correction after the flight are in rows 35 and 36 of this file / MEASUREMENTS.md.
35. Deferred polls and old rows: the statement's "do not poll" rule is the hint; a `k_msleep(1)`
    poller while an answer is pending is caught by `deferred-deadline` on every seed and by
    `idle-cost` on about half; the ms/1 ms wake designs additionally lose the grid on the twin
    (row 22 still holds at level 2).
36. D6 graded rows and red-team rows flown on qt07-l1/l2; the starter still scores its
    baseline 2 points (2 of 29 at level 2, 6.9 %). See MEASUREMENTS.md.
37. D1 level 1 unchanged: `git diff --stat 8fe434aa HEAD` touches no level 1 path; level 1's
    plans of seeds 1..20 are byte-equal to `8fe434aa`, and level 1's matrix on qt07-l1 does
    what it did on qt04-l1 (no row differs).
38. Model and trusted files after qt06: no change to `trusted/model/meter.py`,
    `trusted/tools/`, `trusted/renode/MeterPeer.cs` or the given firmware in qt07; the tree's
    model remains the one at `6fc60f35` (qt06 repairs), unchanged since.
