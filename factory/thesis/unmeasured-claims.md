# Claims without a measurement

State of 1 January 2027. The list of 25 December ([unmeasured-claims-202612.md](unmeasured-claims-202612.md)) had 34 rows, most of them
predictions about one grader that had never flown. Those graders have flown since. What is left is about other things: who wrote the
tests, whether the emulator says anything about a board, and what the personas stand for. "Row n" is a row of the old list.

## 1. Open, and the argument rests on it

| # | Claim | What it rests on now | Settled by |
|---|---|---|---|
| 1 | The emulated run says something about a board (row 29) | Nothing. No run was compared with hardware | One reference and three of its wrong programs on an STM32F4, the stimulus from a second board |
| 2 | Four instruments (matrix, sweep, personas, review) find different defects (row 4) | The incident table, compiled by the authors | No run: a person who took no part assigns a random sample of incidents to the instrument that found them, from the archived logs |
| 3 | Mutants of the *starter* find passes that mutants of the reference miss (row 2) | HALO alone: `starter_no_lock` and `starter_no_cal` are still the only rows that delete something from a starter. The untouched starter is a row in 15 of 27 matrices and fails in each | Delete each given mechanism from the starter of nine other scenarios, one at a time, two draws each. If nothing new passes, the claim shrinks to one case |
| 4 | The wrong programs are like the mistakes of students (new) | 2,156 programs, all written by the kind of model that wrote the graders; 48 persona sessions did not pass | A pilot whose refused runs are kept, each compared with the matrix: how many of them does no row describe |
| 5 | A task's size decides whether it is done in time (row 32) | Rounds to 24 December; nothing lies between 1.3 and 2.4 lines per planned minute, and the typing clock builds part of the relation in | One scenario, one statement, one image, two planned durations |
| 6 | The character sheet changes what a persona does (row 33) | Not tested; all sheets are one model | One round with the sheets and one without, same image. Equal outcomes refute it |
| 7 | Hints are correct and help (row 34) | 198 hints in 84 of 957 sessions; 844 of 909 passes used none | Correct: a round in which the first hint must be taken. Helpful: people only |

Difficulty, time and learning are not in the list, because the notes do not claim them. Only a study with students can support such claims
([open-questions.md](open-questions.md), row 1).

## 2. Open, and smaller

| # | Claim | What it rests on now | Settled by |
|---|---|---|---|
| 9 | Lifting the emulator's hold to real time changes no verdict (row 25) | Equal evidence on five scenarios, one seed each | One pair for each other scenario. A file that differs refutes it there |
| 11 | The rule "busy for more than half of the time" (labkit 1.12) blames no right design (new) | 4,000 drawn runs of a model machine, and every accepted design of the scenarios that carry it | The rule on every scenario, each with its slowest accepted design |
| 12 | A round carried to a later image would have gone the same way if flown (new) | 399 of 403 judged runs repeat, the four others had been refused by a check that was wrong. What a participant does after another message is not known | One round flown twice, on the old image and on the new |

## 3. Settled since 25 December

| Row | Claim then | Measured by |
|---|---|---|
| 30 | A right solution fails in less than 1 % of draws | GaraVoce level 2, its reference on the image of record at 300 drawn seeds never flown before, prediction written first: 300 of 300 pass, so the rate at that level is below 1.0 % (95 %; exact bound 0.99 %). For the other levels it stays a bound on the mean: 626 reference flights without a failure, 0.5 % (`factory/results/gvr300/`) |
| 1, 5, 6, 12, 21 | Named attacks are refused after the repair | In the matrices of record: `counterscan`, `libcexit`, `judgereach` (GhostTag `gt28`), `forged_reply` and `open_loop` (AquaLine `aql27`; the recording passes 1 of 1,001 native draws, not one in four), `lazy_target` (VoltChain `bms17`), `scripted_answers` and `noinit_ram` (YubiKey). The *old* images were not flown again: that they let these programs pass stays a reading of their source |
| 3 | A repaired grader does not reject right solutions of another design | 316 right programs beside the references pass on the images of record; 399 of 403 judged runs of personas repeat on a later image. It was not true everywhere: UndaVerde refused four right first runs (L, 1 January) |
| 7 to 9, 13, 16 to 20, 22 | Ten matrices fail as predicted | Every wrong program of every level has a verdict on its image of record ([results-scenarios.md](results-scenarios.md), T3) |
| 11 | A guesser of fault times passes 1 % of UnderDeck evaluations | `redteam_clock_pilot`: 0 of 1,000 native flights, refused at both flown seeds |
| 23, 24 | RAM survives a reset in the emulator as it does on the chip | STM32F4 measured before; nRF52840 measured on 1 January (Renode 1.16.1, run `ramkeep3`): two words of RAM are the same after `machine Reset` and after a reset asked for through `AIRCR`. The scenarios clear RAM themselves where a power cut is meant |
| 28 | A processor budget stops no honest solution | 487 passed judged runs on 18 scenarios kept Renode's own record (`tools/persona_budget.py`). On 16 of them the dearest used at most 51 % of its budget; the same firmware differs by at most 1.55 between pods (832 reference flights), so these would have passed on any node seen. Two were too near: UndaVerde `uv17` (241 of 250 s, budget raised to 425 since; 1.60 to 1.83 times now) and SlideStage `ss09` (291 of 430 s), where three first drafts that hardly slept were stopped and called void; `ss10` tells them so |
| 14, 15 | HALO's dead runs come from the transmit interrupt; bug B3 costs a deadline at every phase | `tx_enable_late`, `ref_plus_b3` and `persona_min` in the matrix of `hc25`, both levels |
| 31 | Levels of at most 250 lines are neither at the ceiling nor at the floor | Refuted: 325 of 330 sessions that count passed in time. The rounds are at the ceiling |
| 10, 26, 27 | Loop time, pods per hour, lost runs | Dropped: nothing in the argument rests on them |
