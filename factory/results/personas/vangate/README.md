# VanGate: persona rounds

## Rounds 1 to 3: `vg09-l1`, `vg09-l2`, `vg09-l3` (2026-12-26 09:09 to 10:29, `audit/vangate` a2799f5)

The first rounds on the images of record (every other gate item PASS). Six personas per level,
DeepSeek V4.1 Flash, 120 / 100 / 100 session minutes, two sessions at a time. Tables:
`round_table.py factory/results/personas/vangate --tag vg09-l1` (`vg09-l2`, `vg09-l3`).

| Level | Image | Passed | In budget | First run | Minutes at pass | Hints | Mean SUS |
|---|---|---|---|---|---|---|---|
| 1 | `vg09-l1` | 6 of 6 | 6 | 1 | 34 to 109 | 2 | 62.5 |
| 2 | `vg09-l2` | 6 of 6 | 5 (Darius 104 of 100) | 4 | 24.8 to 104 | 0 | 74.6 |
| 3 | `vg09-l3` | 6 of 6 | 6 | 4 | 26 to 58.4 | 0 | 74.2 |

Gate item (g): PASS at all three (not every session passed at the first run without a hint). A
ceiling, as everywhere: DeepSeek personas show that the levels can be solved from the statement,
not how hard they are for a student. Level 3 is the thinnest: four of six at the first run, all
done in under an hour of 100 minutes.

A first attempt at these rounds (07:08 to 09:09) never started: the hint file was in the tree's
format, without `## Hint N` headings, and each session ended with exit 2 before it began. Hints
are now per level in `factory/personas/hints/vangate-vg09-l{1,2,3}.md`.

**"Hints taken" means little here:** the image ships `hints.md` inside the participant's
`problem/` directory, so a persona can read every hint without asking.

**What the personas found** (each named by two or more unless said):

| Finding | Who | Status |
|---|---|---|
| Rule 2 says the values are 0 before any accepted `0x1A0`/`0x130`; the host suite wants BattLow 1 there, because a state of charge of 0 is under 10 %. Both sentences are in the statement and they disagree for the reader; 12 to 35 minutes each | Ana, Ioana, Sofia (level 1) | open: one sentence in rule 2 (the fields are computed from zero inputs, so BattLow is 1) |
| DLC, E2E, CRC, ISO 15765-2, UDS, NRC, DID, P2, S3, STmin, BS and xorshift32 are used without expansion | Sofia at every level; E2E, ISO 15765-2, NRC, DID, P2, DLC and xorshift32 each in two or three `confusing_terms` lists | open: glossary |
| At levels 2 and 3 the statement lists the files of the lower levels as "you write", and they are already filled in; which TODOs are the level's own shows only after a first run | Ioana, Sofia (level 2), one session at level 3 | open: a statement per level that says what is given |
| The "0.01 kW" wording of hint 3 misleads | Sofia (level 1), alone | open: check the wording against the codec header |
| Level 3: the order of the error answers of service 0x27 during lockout, and whether the S3 timeout locks or only ends the session, are left to "the literal wording" | Sofia | open: one sentence each; the tests accept the literal reading |
| The Motorola against Intel bit numbering | two `confusing_terms` lists at level 1 | no stuck point came of it |

The typing allowance rejected or charged a block in six sessions (a persona wrote a whole module at once);
that is the harness's pace model, not the scenario.
