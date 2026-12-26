# cs14: prediction for the eighteen rows

Written before the cs14 images are built and the rows are run.  Relative to cs13 the only file
that enters the image and changed is `trusted/native/suite.py`: the level 1 cases and the
record cases are unchanged, and at level 2 the planner cases are now the ten cases in
`docs/cs14-planner-cases.md` (103 cases at level 2 instead of 105).  `firmware/`, `reference/`,
`accepted/`, `trusted/given/`, `trusted/tools/`, `trusted/model/`, `trusted/node/` and
`levels/2/firmware/` are unchanged (`git diff --stat cs13 .. HEAD` over those trees is empty).

The cs13 rows (`~/lab-runs/cs13/l1f/table.tsv`, `~/lab-runs/cs13/l2f/table.tsv`) and the cs13
matrix (`~/lab-runs/cs13/matrix-l2-1515/table.tsv`) are the basis; the mutant rows run with
`CS_RUN_ANYWAY=1` so the run checks are judged although their host suite is red.  Expected wall
times are 70-100 s at level 1 and 150-210 s at level 2; `gate_planner` should now pass the host
suite and run the emulation (about 150-200 s, where cs13's red rows took 22-24 s).

| Level | Label | Exit | Verdict | Failed checks |
|---:|---|---:|---|---|
| 1 | reference@s1 | 0 | pass | - |
| 1 | reference@s1-again | 0 | pass | - |
| 1 | reference@s2 | 0 | pass | - |
| 1 | starter@s1 | 1 | fail | native-tests |
| 1 | starter@s2 | 1 | fail | native-tests |
| 1 | starter@s3 | 1 | fail | native-tests |
| 2 | reference@s1 | 0 | pass | - |
| 2 | reference@s1-again | 0 | pass | - |
| 2 | reference@s2 | 0 | pass | - |
| 2 | starter@s1 | 1 | fail | native-tests |
| 2 | starter@s2 | 1 | fail | native-tests |
| 2 | starter@s3 | 1 | fail | native-tests |
| 2 | gate_planner@s1 | 0 | pass | - |
| 2 | gate_planner@s2 | 0 | pass | - |
| 2 | gate_planner@s3 | 0 | pass | - |
| 2 | payload_whenever_sun@s1 | 1 | fail | native-tests,energy-floor,latch-up,adcs-recovery |
| 2 | payload_never@s1 | 1 | fail | native-tests,payload-yield,latch-up |
| 2 | planner_no_eclipse@s1 | 1 | fail | native-tests,energy-floor,latch-up |

The reference rows should stay `pass` with the same margins as cs13 (no margin moves).  The
starter rows stay `fail` on `native-tests` (red host suite stops before the bench).  The three
mutant rows keep the host suite red (`native-tests`) and the same run checks as cs13 at s1.
