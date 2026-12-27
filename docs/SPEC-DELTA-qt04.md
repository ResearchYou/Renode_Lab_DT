# What the spec should say differently after build step 5

This one file replaces `SPEC-DELTA-qt02.md` and `-qt03.md`: rows 1 to 19 are theirs that still hold
(1 and 14 updated; 16's numbers are still the budgets). Sentences to replace in
`factory/plans/tickless/SPEC.md` (hub). Numbers: `MEASUREMENTS.md`. The tree's
`trusted/model/meter.py` is now the model: the hub's copy lacks the pulses of one instant.

1. Status line, "no reference, no level 2 draw and no mutant patch has run yet" ->
   "both references pass 40 seeds a level (qt02-d5-l1, qt02-d5-l2); of the mutants,
   every row of section 6 has flown at both levels (qt04)."
2. Section 1, table and "with 20 %" rows (132 / 15) -> "Measured on the references: 92 typed lines
   at level 1, 10 at level 2 (from the level 2 starter, its comments included)."
3. Section 6, row 6, "`k_sleep(period)` after the read" -> add: "A `k_timer` restarted with a
   relative period from the woken thread is not this mutant: the kernel takes the added tick off,
   the grid holds and every check passes (qt02-d6-rel). It is an accepted alternative."
4. Section 8, "Renode wall | 7.0 s tickless, 9.6 to 9.7 s ticking (level 1 draw, smoke firmware)"
   -> "7 s tickless, 9 s ticking; a whole graded evaluation 24 s (L2) and 27 s (L1) (qt03-rows)".
5. Section 9, "Still assumed", row "the given start" -> measured: 2 to 4 us (qt02-q1).
6. Section 9, row "level 2 draws, the period command, `BWIN` windows, `OVF`" -> flown
   (qt02-d5-l2; `OVF` by the starter, qt02-d6-rest).
7. Section 9, row "the second, empty read": "3 us after the first" -> "4 us" (qt01-cost2).
8. Section 9, row "a real answer" -> 2881 ticking, 3133 tickless; 22 to 23 us to the first byte.
9. Section 9, row "a parked `main` ..." -> at level 1 it passes every check on seed 1
   (qt02-parked1); level 2 not flown.
10. Section 9, "A question for build step 2" and its measurement paragraph -> "No. Renode reports
    `for (;;);` as waiting for an interrupt (199 of 300 samples, as the sleeping firmware), so the
    state does not separate them (qt02-q1, qt02-parked1)."
11. "Margins" table: add the twin's worst values of `MEASUREMENTS.md`; note the single read 550 us
    late (tickless, one tick), which the model (83 us) does not produce.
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
16. Section 5, processor budget, "90 s stays the estimate" -> 40 s (L1) and 30 s (L2), at least 3.6
    times the reference's most (11.1 and 8.0 processor seconds).
17. Section 5, "about 75 wall s a virtual second of spin" -> with the cap raised a `k_yield` spinner
    reaches 1.1 virtual s in 40 wall s (L1) and 0.8 s in 30 (L2).
18. Section 9, "Second risk: level 2 is small" -> of three inherited traits only a 5 ms housekeeping
    thread is punished (by `idle-cost`, level 2); a semaphore a pulse and an answer delayed one tick
    pass both levels (MEASUREMENTS.md).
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
    flown.
