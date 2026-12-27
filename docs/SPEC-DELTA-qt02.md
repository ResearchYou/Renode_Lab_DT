# What the spec should say differently after build steps 2 and 3

Sentences to replace in `factory/plans/tickless/SPEC.md` (hub). Numbers: `MEASUREMENTS.md`.

1. Status line, "no reference, no level 2 draw and no mutant patch has run yet" ->
   "both references pass 40 seeds a level (qt02-d5-l1, qt02-d5-l2); of the mutants,
   relative_sleep and tickless_not_enabled have run as C."
2. Section 1, table and "with 20 %" rows (132 / 15) -> "Measured on the references: 92 typed lines
   at level 1, 9 at level 2."
3. Section 6, row 6, "`k_sleep(period)` after the read" -> add: "A `k_timer` restarted with a
   relative period from the woken thread is not this mutant: the kernel takes the added tick off,
   the grid holds and every check passes (qt02-d6-rel). It is an accepted alternative."
4. Section 8, "Renode wall | 7.0 s tickless, 9.6 to 9.7 s ticking (level 1 draw, smoke firmware)"
   -> "7.1 s tickless, 9.5 s ticking (references)".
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
