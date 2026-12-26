# cs09: prediction, written before the first row of the cs09 batches (26 Dec, 05:58 EET)

Reasoning only: no image of this task has been built or run yet. The checks are those of
`trusted/tools/check_run.py` R1 to R15 unchanged; the rows use the stand-in starters committed
before this file and the silent OBC `trusted/smoke/sleep` (boots, sleeps, sends nothing).
`native-tests` is declared in the check table and not recorded in step 4.

## Rows and predictions

The brief fixes the row list at 14 rows in all while listing 8 rows per level (16): run 14 as
below, the silent OBC once at level 2 (its run checks are all twelve of the table) and the
level 1 reference at seeds 1, 2 and the seed 1 repeat (level 1 seed 3 is left out so the total
stays 14).

Exit 0 means pass; 1 fail; 3 void. "failed checks" lists every check predicted to fail; the rest
of the level's checks pass, except `native-tests`, which is not recorded.

| Row (level, tree, seed) | Verdict | Failed checks | Renode wall, predicted |
|---|---|---|---|
| l1 reference@s1 | pass | - | 66 s (cs07: 66.1 s) |
| l1 reference@s1-again | pass | - | 66 s |
| l1 reference@s2 | pass | - | 66 s |
| l1 starter@s1 | fail | hk-packets, hk-truth, commands-accepted, commands-refused, safe-mode, mode-logic | ~60 s |
| l1 starter@s2 | fail | hk-packets, hk-truth, commands-accepted, commands-refused, safe-mode, mode-logic | ~60 s |
| l1 starter@s3 | fail | hk-packets, hk-truth, commands-accepted, commands-refused, safe-mode, mode-logic | ~60 s |
| l2 reference@s1 | pass | - | **137 s** (cs07 range 133 to 141 s) |
| l2 reference@s1-again | pass | - | 137 s |
| l2 reference@s2 | pass | - | 137 s |
| l2 reference@s3 | pass | - | 137 s |
| l2 starter@s1 | fail | hk-packets, hk-truth, commands-refused, mode-logic, payload-yield, power-cut, latch-up, adcs-recovery | ~137 s |
| l2 starter@s2 | fail | hk-packets, hk-truth, commands-refused, mode-logic, payload-yield, power-cut, latch-up, adcs-recovery | ~137 s |
| l2 starter@s3 | fail | hk-packets, hk-truth, commands-refused, mode-logic, payload-yield, power-cut, latch-up, adcs-recovery | ~137 s |
| l2 silent@s1 | fail | hk-packets, hk-truth, commands-accepted, commands-refused, safe-mode, mode-logic, bus-discipline, energy-floor, payload-yield, power-cut, latch-up, adcs-recovery | ~137 s |

## Why

- **References.** The staged references pass every requirement on 1000 of 1000 native seeds at
  both levels after cs08 (worst R3 99 ms level 1, 201 ms level 2); the cluster runs of the same
  code at seeds 1 and 6 passed in cs07. The two seed 1 rows of a level should also leave
  `bus.log` and `radio.log` byte-identical.
- **Level 1 starter.** The four modules are empty: `bench_switches` still sends the all-off
  0x200 keepalive every 500 ms (bus-discipline passes), the main loop sleeps and Renode reaches
  the end (run-completes passes), no telemetry packet is valid, no ACK is sent, the mode never
  leaves DETUMBLE and the switches are off, so hk-packets, hk-truth, commands-accepted,
  commands-refused, safe-mode and mode-logic fail.
- **Level 2 starter.** It is the level 1 reference with the given working planner and the
  do-nothing record and fault files, the same behaviour as the `level1_solution` mutant of
  cs08. At seeds 1 to 3 cs08 measured it failing R2, R3, R6, R9, R12, R13, R14, R15 and passing
  R11; it passes R1, R4, R5, R7, R8, R10 and bus-discipline. The four failed checks map to
  hk-packets (R2), hk-truth (R3), commands-refused (R6), mode-logic (R9), payload-yield (R12),
  power-cut (R13), latch-up (R14) and adcs-recovery (R15). R11 passes at seeds 1 to 3 (cs08
  saw it fail first at seed 5).
- **Silent OBC.** It sends no frame at all, so no housekeeping, ACK, switch or telemetry exists
  and every run check fails; the bus and radio nodes still log their own END lines, so
  run-completes, build and trusted-inputs pass.
- **Renode wall.** cs07 measured 140.5 s (seed 1) and 132.6 s (seed 6) for the level 2
  reference on k8s-worker2; point prediction 137 s, range 133 to 141 s for all level 2 rows.
  Level 1 measured 66.1 s in cs07.
