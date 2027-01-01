# Claims without a measurement, as of 25 December 2026

> Superseded by [unmeasured-claims.md](unmeasured-claims.md) on 1 January 2027; kept because its row numbers are cited.

The notes contain 34 statements that no run, or no sufficient run, supports yet. The most important are the first
four: the repaired graders have hardly been attacked in the emulator, and the second claim of the
method chapter rests on one scenario. State of 25 December 2026, 04:40; runs were still going on.

**Reading the tables.** *Basis* is what the claim rests on now. "Host simulation" is a native model of the
trusted nodes, written by the lane that made the change. "Reading" means source code or logs were read. *Settled by*
names the run and the outcome that would refute the claim where that is not obvious. `Q/`, `S:`, `L:` and `runs/` are explained in
[method.md](method.md), Sources. Before any row: rebuild the image from the branch head, because an image older than its
tree says nothing about the tree.

## 1. Claims that carry the argument

| # | Claim | Basis | Settled by |
|---|---|---|---|
| 1 | The separate judge process stops the forgeries of GhostTag's suite (method 4) | Tests on the host; `gt21b` ran only the reference | `counterscan`, `libcexit` and `judgereach` on `gt22`, two sectors. The first two also on `gt20`, where they must pass: `libcexit` was shown on the host only |
| 2 | Mutants of the starter find passes that mutants of the reference miss (claim 2 of the opening) | HALO only: rows `starter_no_lock` and `starter_no_cal` are the only ones of this kind in the EXPECTED files | For each other scenario, delete each given mechanism from the starter, one at a time, and run it at two draws. If nothing new passes in nine scenarios, the claim shrinks to one case |
| 3 | A repaired grader does not reject correct solutions of another design (threats of the opening) | Host simulation for GhostTag (9 persona solutions) and AquaLine (12). In the emulator: one AquaLine persona solution at one draw, one second design at three draws, three YubiKey designs at two seeds | Every finished persona solution accepted by a reviewer, on the current image of its scenario, at two draws. Each failure is a false rejection to explain |
| 4 | Three instruments find different defects (claim 1 of the opening) | The incident table, compiled by the authors | No run: a person who took no part assigns a random sample of incidents to the instrument that found them, from the archived logs |

## 2. Claims about single graders

| # | Claim | Basis | Settled by |
|---|---|---|---|
| 5 | `aql15` passes a controller that forges a device's reply, 27 of 27 (row 30) | Host simulation; the *repair* is measured at one draw on `aql17` | `redteam/forged_reply` on `aql15`, phases 0 and 149 |
| 6 | A played-back AquaLine run passes about one seed in four | Host simulation, 34 of 120 seeds; one failing seed in the emulator | `open_loop` on `aql17` at 20 seeds. Until then "grade on three seeds" is advice |
| 7 | AquaLine's other mutants fail as predicted | 78 of 79 have no verdict on `aql17` | Pack `mutants`, 324 rows; phase 0 first |
| 8 | A controller that stops at 28.8 s now fails `poll-coverage` | Host simulation; the row was lost to incident 35 | `bus_stops_at_29s@p0` on `aql17` |
| 9 | UnderDeck's new grader judges correctly at all | Native flights only; no emulator run of `o8` or later had finished | Reference at seed 17, three starters, both red-team trees, 54 mutants at two seeds, on images of e9f9341 |
| 10 | UnderDeck's reference meets the 300 us loop limit | Instruction count, about 30 us | The latency value of the reference run in row 9 |
| 11 | A guesser of fault times passes 1 % of UnderDeck evaluations (row 32) | Native flights, 10 of 1,000 | `clock_pilot` at 60 seeds in the emulator: more than 3 passes contradict 1 % |
| 12 | `bms11` passes `lazy_target`, which does almost nothing on the target | Host simulation, one phase | `lazy_target` on `bms11` at phase 0, then on the current image, where seven checks must fail |
| 13 | VoltChain's 56 mutants fail as predicted, at every draw | Host simulation at four phases; `bms12` has one passing reference run | `rows-a1`, `rows-b`, then the full matrix at two draws |
| 14 | The race in the transmit interrupt caused HALO's three dead reference runs on `hc14` | A native test shows the mechanism; the cause is inferred | The old transmit code (`tx_enable_late`) on `hc16-l2` at 20 phases: a stop after the same kind of frame |
| 15 | Bug B3 costs HALO a deadline at every phase | Model at all phases; the runs of `ref_plus_b3` in one batch of 12 on the image before `hc16` agreed with it | `ref_plus_b3` and `persona_min` on `hc16-l2` at 12 phases; then the 48 mutants |
| 16 | PressGuard's 65 mutants fail on every seed, and `arm_shortcuts` passes | Host simulation of the five boards. One reference run passed on `ps12-l2`, 15 of 15 | New images from cc9d52f, then reference, starter, both red-team trees and the matrix (285 rows) |
| 17 | QuakeNet's mutants fail as predicted at both levels | Host simulation, seeds 1, 2 and 4. References and starters are measured | 50 and 37 rows on `qn10` and `qn10-l2`, seeds 1, 2 and 4 |
| 18 | VanGate's level 2 mutants fail at three pairs, and level 1 grades | 11 rows at three pairs measured by the worker, not reviewed | The 39 missing level 2 rows and the whole level 1 matrix |
| 19 | SkyPatch rejects the nearest wrong counter and an unverified application | Not run according to the gate table; `result_before_record` has since failed at two cut settings | `counter_minus_one` and `app_no_verify` at two cut settings on the final tree |
| 20 | An endless loop after the last answer fails only `run-completes` on YubiKey | Not run | `busy_after_done` and `l4_busy_after_done` on an image of the branch head |
| 21 | `yk12` could be passed without storing anything in flash | Reading and host simulation | `scripted_answers` and `noinit_ram` on `yk12` |
| 22 | GridSync grades at level 2 | Host simulation, 200 draws; level 1 has one reference and one starter run | Reference and starter of level 2, then the mutants of both levels at two seeds |

## 3. Claims about the emulator and the platform

| # | Claim | Basis | Settled by |
|---|---|---|---|
| 23 | RAM outside the segments of the reloaded ELF survives `machine Reset` | Inferred from how `LoadELF` works | A word above `_end`, read before and after a plain reset |
| 24 | The same holds on the nRF52840 and on Renode 1.15.3 | Not measured | A `__noinit` counter in a GhostTag tag; the STM32F4 probe on the old image |
| 25 | Lifting the hold to real time changes no verdict | Identical evidence on five scenarios, one seed each | One pair of runs for each scenario not yet tried, at the same seed. A differing file refutes it for that scenario |
| 26 | One CPU with `--plain` gives more verdicts per hour than two with a spinning console (row 28) | Processor time of single runs | The same 20-row pack in both modes on one empty node, counted in rows per hour |
| 27 | Runs lost before 25 December were evicted for lack of disk (row 25) | Inference from four periods of disk pressure | No run: compare the times of lost runs, for example `hc15rv` at 00:51, with the node's event log. A loss outside the four periods has another cause |
| 28 | A processor budget of three times the reference never stops an honest solution | A choice. AquaLine's persona solutions used a third of it, YubiKey's largest leaves a factor of 2.6 | The slowest accepted persona solution of each scenario on a loaded node; budget used is reported |
| 29 | The emulated run says something about a board | Nothing | One reference and three of its mutants on a real STM32F4, with the stimulus from a second board |

## 4. Claims about statistics and personas

| # | Claim | Basis | Settled by |
|---|---|---|---|
| 30 | A correct solution fails in less than about 1 % of draws | 20 to 30 emulator draws per scenario at most, UnderDeck 129; larger numbers are native | 300 random, independent draws of one reference in the emulator: no failure bounds the rate at 1 % |
| 31 | Levels of at most 250 lines are neither at the ceiling nor at the floor | None of the new levels has had a persona | One round of six sessions per new level, after the gate. All passing at the first run, or none in budget, refutes it |
| 32 | Tasks above 1.3 lines per planned minute fail for size | No round lies between 1.3 and 2.4, and the typing clock builds part of the relation in | One scenario, one statement, the same image with two planned durations that give 1.3 and 1.8 |
| 33 | The character sheet changes what a persona does | Not tested; all sheets are one model | One round with the sheets and one with the sheet text removed, same image. Equal outcomes refute it |
| 34 | Hints are correct and useful | 63 hints in 30 of 165 sessions | A round in which the first hint must be taken shows whether hints are *correct*. Whether they help needs people |

Difficulty, time and learning are not in the list, because the notes do not claim them. Only a study with
students can support such claims ([open-questions.md](open-questions.md), row 1).

## Order

Rows 1, 5 and 12 are few runs and decide whether the central incidents are measured or predicted. Rows 9, 13, 16 and 17
turn four graders from predicted to measured. Row 2 needs new mutants first. Row 3 needs only stored solutions.
