# GridSync: persona rounds

## Rounds 1 and 2: `gs05-l1`, `gs05-l2` (2026-12-26 07:26 to 08:31, `gridsync/scenario` 194de04)

The first rounds of GridSync (every other gate item PASS, promoted the same morning). Six personas
per level, DeepSeek V4.1 Flash, 100 session minutes, two sessions at a time. Tables:
`round_table.py factory/results/personas/gridsync --tag gs05-l1` (`gs05-l2`).

| Level | Image | Passed | In budget | First run | Minutes at pass | Typed lines | Hints | Mean SUS |
|---|---|---|---|---|---|---|---|---|
| 1 | `gs05-l1` | 6 of 6 | 5 | 2 | 35.6 to 114 | 89 to 206 | 0 | 72.5 |
| 2 | `gs05-l2` | 6 of 6 | 6 | 1 | 23.8 to 69 | 60 to 95 | 3 | 66 |

Gate item (g): PASS at both levels. A ceiling, not a floor (LEDGER, 26 Dec 05:35). Level 2 is the
first round of this model where most sessions needed a second run and two took hints: the servo
swings when the filter waits for 8 samples, and four of six ran into it (hints 12 and 13 name it).

**What the personas found**

| Finding | Who | Status |
|---|---|---|
| Host tests `offset-ahead`, `offset-behind` die with signal 11 when `exchange_offset` calls `gc_cable_asymmetry_ns()`: the function reads a register at 0x50000000, unmapped on the PC; the level 1 statement says the cable is symmetric | Andrei (level 1); the term confused three more | **defect**: a given function that kills the host suite without a message |
| Host-test failures do not show the expected value (`x_rx returned 0, 0, 0, 0`; `filter-00` to `-04`) | Darius (1), Ioana (2) | open |
| Level 2 statement points to section 5 for the comparison order and section 11 for the asymmetry; they are in sections 3 and 2. `bmca.c`'s starter comment cites the statement wrongly. | Sofia, Ana (2) | open |
| The statement sends the reader to `docs/hints.md` (line 126), which is not in the workspace | Ana (2) | open |
| `correctionField` in 1/65536 ns, HOLDOVER against UNSYNC, BMCA never expanded, ppb against ppm | most sessions | open: glossary |
| Which Follow_Up and Delay_Resp still belong to the running exchange (section 4) | Ana, Ioana (1) | read twice, then solved: the section is exact but dense |
