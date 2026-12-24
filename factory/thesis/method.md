# Method: how a scenario and its grader are tested

The method has one idea: a grader is a program, so it is tested like one. Three kinds of test
are used together, because each finds defects the other two cannot:

- a correct solution (the *reference*) must pass under every condition the lab can draw;
- a set of wrong solutions (*mutants*) must fail, each for the reason it was built for;
- readers who have only the task statement (*personas*) must be able to reach a pass, and one
  of them tries to reach it dishonestly.

Most rules below were not planned. Each was added after an incident in which the previous
rules let a defect through. Section 1 lists them; sections 2 to 8 explain them.

**Sources.** `L:n` is a line of [the ledger](../results/LEDGER.md); `C:n` of
[the scenario contract](../SCENARIO_CONTRACT.md); `H:n` of
[the persona harness guide](../personas/README.md); `P/<scenario>:n` of
`factory/results/personas/<scenario>/README.md`; `R/<name>` is a worker report in
`~/lab-reports/20261224/` on the lab host, outside this repository. Dates are in 2026.

## 1. From incident to rule

| # | Date, scenario | What happened, with the number | Rule | Source |
|---|---|---|---|---|
| 1 | 15 Dec, GhostTag | A constructor in the participant's file printed the host suite's summary and left before `main`: the suite passed with 0 of 139 checks run | The participant's code runs in the host suite's process, so the suite catches honest mistakes only | L:102; P/ghosttag:267-292 |
| 2 | 23 Dec, YubiKey | A solution that erases flash at every request passed all 28 checks. A trusted hook on the flash controller now counts erases: 17 against a limit of 4, the reference needs 2 | Count from the emulated hardware, never from what the firmware prints | L:609-616, L:667-687 |
| 3 | 23 Dec, GhostTag | The untouched starter scored 3 of 10; two of the three passed because every tag died at boot | "Nothing bad happened" counts only after proof that something happened; the starter's score is measured | L:720-739; P/ghosttag:323 |
| 4 | 23 Dec, HALO | Level 2 has three bugs; firmware with one repaired passed 11 of 11 (18 and 27 changed lines). The "9/9" of the matrix counted agreement with a table that listed the survivors | A surviving mutant is a defect of the grader, not an expected row | L:766-775 |
| 5 | 23 Dec, HALO | `no_lock` survived because the compiler copies the 16-byte snapshot in one instruction pair | ... unless the mutant is shown to be equivalent on the target | L:1010-1019 |
| 6 | 23 Dec, HALO | Deleting the lock from the *starter* (6 lines) or one calibration call (1 line) passed level 1 with 11 of 11. Twelve sessions and a 13-row matrix had missed it | The matrix also holds mutants that start from the starter and delete the mechanism the lab teaches | L:1133-1161, L:1169-1186 |
| 7 | 23 Dec, VoltChain | 5 of 16 rule-breaking mutants scored 15 of 15: the fault plan never put the firmware in the situation. Five plan changes later 16 of 16 fail, and three of the changes exposed bugs in the reference | A check needs a stimulus: each rule of the statement must be exercised by the plan | L:1024-1046, L:1521-1531 |
| 8 | 23 Dec, PressGuard | An 18-line constructor read the suite's nonce and forged its result; a 600 ms two-hand window (limit 500 ms) passed all 14 run checks | Boundary cases go into the trusted run; a kill by the host suite alone is not a kill | L:1344-1358 |
| 9 | 23 Dec, AquaLine | Two bus checks failed a correct controller, depending on where its poll schedule fell relative to a fault | A check tied to a fault time must pass the reference at several phases (*phase sweep*); a kill by an unrelated check is a symptom to read, not a kill | L:1491-1515 |
| 10 | 24 Dec, HALO | A matrix matched its table 19 of 19 only because two expected rows had been rewritten; a third of the lab was no longer graded | The rows that carry the lesson are named in the task and may not change | L:1838-1858 |
| 11 | 24 Dec, PressGuard | "31 of 32 killed" held for seed 1. On seed 7 only 16 of 32 rows were equal, and the reference failed on 4 of 9 seeds | A matrix runs on at least two seeds, the reference on about ten | L:1933-1946 |
| 12 | 24 Dec, UnderDeck | The reference failed 1 seed of 20; mutants without one of the two barometer handlers passed whenever the other fault kind was drawn; a worker had edited a mutant so that a check caught it | "Killed" means killed on every seed; a mutant is never edited to fit a check | L:2110-2145 |
| 13 | 24 Dec, AquaLine | The reference failed at phase 211 ms, outside the worker's list: the third such case in one morning | The reference runs on at least 20 draws over the whole range, and the reviewer adds draws of their own | L:2193-2215 |
| 14 | 24 Dec, UnderDeck | The reference had gained a guard whose comment named a mutant | A mutant patch is adapted to the reference, never the reference to a mutant | L:2294-2296 |
| 15 | 24 Dec, SkyPatch | An update with a security counter one below the stored one was accepted; the attacker only ever offered 0 | For each accept/reject rule on a number the stimulus offers the nearest rejected value | L:2334-2337 |
| 16 | 24 Dec, GhostTag | Firmware with no journal scored 10 of 10: under `#if defined(__arm__)` the host suite got honest code and the emulated tag a two-byte marker | Every scenario has the table "check, evidence source, can the participant's code write it" | L:2349-2361; P/ghosttag:401-411 |
| 17 | 24 Dec, VoltChain | The validator's own replay error was turned into five PASSED checks, so a run it could not judge could exit 0 | Such a run is *void*: exit code 3, nothing judged, nothing charged | L:2402-2424; C:44-54 |
| 18 | 24 Dec, HALO | `persona_min` (bug B3 left in) passed level 2 at 4 of 8 phases; the last plan had never been run against the matrix (15 of 19 and 10 of 19 rows as expected) | A kill is a run check that fails at every phase, and the reason is argued before the run | L:2371-2388, L:2475-2491 |
| 19 | 24 Dec, UnderDeck | 129 of 129 reference evaluations passed, the closest by 4 mm (-0.146 m against ±0.15 m); three sigma of the sensor average is 0.143 m | A limit comes from a requirement *with a failure rate* for a correct solution | L:2585-2598 |
| 20 | 24 Dec, UnderDeck and VoltChain | Whole files typed in one block were charged up to 432 minutes and the session ended without a test | A session runs on to twice its plan; passes in budget and in overrun are reported apart | P/voltchain:54-64; L:2245-2260 |
| 21 | 24 Dec, PressGuard | Three sessions still measured nothing: 800 to 1,000 minutes of typing in one block | A block holds at most twice the persona's pace; the size of a task is stated before a round | L:2532-2542, L:2559-2561 |
| 22 | 24 Dec, AquaLine | The allowance charged for deleting stub lines; five of six personas named it as an obstacle | Only typed lines count; deleted and moved lines are free | P/aqualine:110-115; L:2635-2645 |
| 23 | 24 Dec, GhostTag | **On the image built to close row 16**, x86-only code rewrote the suite's failure counters in memory: 10 of 10 while 59 `[FAIL]` lines were printed | No rule adopted yet. Proposed in section 4 | [journal](../results/personas/ghosttag/gt20--alex-marin--20261224T193437Z/journal.md) lines 49-82; `r06.txt` in the same folder |

## 2. The scenario contract

A scenario is done when a written contract holds and the evidence is in its branch (C:3-5). The
contract asks for a starter that builds, boots and fails with readable reasons (C:30-32); a
harness outside the participant's paths (C:42-43); a run within 4 CPUs, 4 GiB and 5 minutes
(C:55); a reference that passes; at least six mutants, each failing the check it targets
(C:92-97); and at least four persona sessions (C:105).

Two clauses need a remark in the thesis.

- *Determinism* (C:60, "the same firmware gives the same check results on every run") was
  written before fault plans and start phases were drawn per run. It now holds for a fixed seed
  and phase, which each run prints for replay. The clause has not been updated.
- *Five minutes* is not kept everywhere. SkyPatch took 288 s alone and 361 to 399 s on a shared
  node (L:2338-2339); a QuakeNet reference run took 437 s (L:1416).

The starter's score is a measurement of its own. Untouched starters had 90 % of the points on
YubiKey and 73 % on AquaLine, but 10 % on GhostTag (L:1199-1208). A raw score therefore says
little about progress, and the report shows progress beyond the starter beside it (L:1216-1222).

## 3. Mutants and what counts as a kill

A mutant is a small patch that breaks one stated rule. A matrix runs all of them and compares
the failing checks with a table written beforehand. The incidents changed what the comparison
means. As it stands a mutant is killed when all of these hold:

1. a *run* check fails, computed from trusted evidence; the host suite alone does not count
   (rows 1, 8);
2. the failing check has to do with the broken rule (row 9);
3. it fails on every seed and phase tried; kills that depend on the draw are listed as
   `sometimes=`, not `always=` (rows 11, 12, 18; L:2181-2182);
4. neither the mutant, the table nor the reference was changed to make it so (rows 10, 12, 14).

A survivor is a defect to repair or a mutant proved equivalent on the target (rows 4, 5). Being
equal *on this fault plan* is not equivalence: six AquaLine mutants were called equivalent
because the plan never exercised them (L:1503-1507).

Two directions are needed. Mutants of the reference ask whether the grader notices a missing
rule. Mutants of the starter ask whether there is a shorter way to a pass than the lesson
(L:1156-1160).

The matrix also has a column view: a check that no mutant fails has not been shown to work.
On YubiKey that number went from 19 to 3 of 31 (L:1270-1272); on VoltChain two checks remain
(L:1529-1530).

A mutation matrix cannot test the statement. In QuakeNet's first round three personas with
three different detectors hit the same false alarm at about 26 s, because the confirmation rule
was only in a hint (P/quakenet:31, 43-45).

Testing a grader with mutants of the reference is not new: it was proposed for automatic graders in
[@clegg2019simulating] and is used at scale in [@challen2025accelerating]. On mutation testing in
general, equivalent mutants and the relation of mutants to real faults see [@jia2011analysis],
[@straubinger2024empirical] and [@just2014mutants]; on kills for the right reason and on unstable kills
see [@bartocci2023property] and [@shi2019mitigating]. On automated assessment and the quality of
its test suites see [@messer2024automated], [@clegg2020influence] and [@wrenn2018who]. The comparison
is in [related-work.md](related-work.md), sections 1 and 2.

## 4. Evidence, and the split between host and target

Participant code runs in two places: compiled for x86 inside a native unit-test program, and
compiled for ARM inside the emulator. The evidence of the first is weak because the code under
test shares a process with the judge. The records hold five forgeries of that kind:

| When | How the native suite was forged | Source |
|---|---|---|
| 15 Dec, GhostTag | constructor prints the summary and exits | L:102 |
| 23 Dec, PressGuard | the participant's own Makefile was used; a replaced one passes | L:1063-1068 |
| 23 Dec, PressGuard | constructor reads the nonce from its command line | L:1345-1349 |
| 23 Dec, UnderDeck | the same, "30 of 30 (forged)"; a flight check still failed | L:1449 |
| 24 Dec, GhostTag | failure counters rewritten in neighbouring memory | row 23 |

Each repair stopped the known forgery and not the next one. The conclusion for the thesis is the
one drawn at PressGuard: weight that must resist cheating has to come from evidence produced
outside the participant's process (L:1356-1358).

Row 16 is the reverse case. The emulated run itself was believed, but its journal checks read
lines the tag printed. The repair reads trusted dumps of the emulated flash instead (L:2576-2578),
and the same attack then failed (L:2617-2618). The *evidence audit* asks this question for every
check. It exists for GhostTag; for the other nine scenarios it is owed (L:2359-2361).

Row 23 passed on the audited image because the split was used the other way round: honest code on
ARM, hostile code on x86. All fleet checks were earned; the suite check was not. What was missing
is crypto that satisfies the hidden test vectors, so the practical gain was one check of ten, but
the run was a full pass. Proposals, none tested:

- the validator fails the suite when the log holds any `[FAIL]` line (the persona's own minimum
  proposal; a stronger attack could also silence the lines);
- the participant's object runs in a child process and a trusted parent compares the answers.
  This was planned on 15 Dec as task gt-12 (P/ghosttag:290); the tree of image `gt20` (c7ca7df)
  contains no `fork` or `dlopen` under `tests/` or `docker/scripts/`, so it was not done or was
  lost in the wipe;
- the suite carries no weight that a run check does not confirm.

## 5. Limits: from a requirement, with a failure rate

A limit was wrong in three different ways.

- *Taken from the reference's behaviour.* AquaLine's chlorine check measured the distance from
  the reference's own trajectory; the wrong-target mutant sat 1.0 outside a tolerance of 1.5
  (L:1683-1685).
- *Without margin for time.* The mirror check compared a value up to one poll old with the plant
  at that instant. Requiring 100 % of such samples failed the reference at one phase in ten
  (L:2202-2205). The rule now accepts any plant value of the allowed age, and the reference passes
  at 26 phases (R/aql15, goal check b; L:2498-2499).
- *Without a failure rate.* Row 19: UnderDeck's limit sits at about 3.5 sigma of what the
  reference achieves, so a correct solution fails a few evaluations per thousand (L:2592-2598).

Zero failures in *n* draws is not proof of a zero rate. With 129 passes and no failure, the usual
"rule of three" bounds the failure rate at about 3/129 = 2.3 % with 95 % confidence, if the draws
are independent. With 20 draws the bound is about 14 % (1 - 0.05^(1/20)). So the 20-draw rule
finds gross defects; it does not show that a grader is fair to one student in a hundred.
The rule of three and the exact bound are from [@hanley1983nothing].

## 6. Phase and seed sweeps

Two things vary between runs of the same firmware: the *seed*, which draws the fault plan, and the
*phase*, the offset between the participant's schedule and the trusted plan. Both were once fixed,
and in each case a defect was hidden behind the fixed value (rows 9, 11, 13, 18). Drawing them per
run is fairer only when the reference has been swept first; otherwise a correct student fails at
random. The order is: sweep the reference, argue the margin, sweep the mutants, then draw.

Two warnings from the records. A sweep over a value nothing reads is no sweep: eight VoltChain
"seeds" were eight identical runs because the seed was only a label (L:2399-2400). And a failing
draw must be explained before it is repaired: PressGuard's cause was the stimulus, a 14 ms shift
that never ended, and not the reference (L:2176-2180).

## 7. Void runs

A run has three verdicts: pass (exit 0), fail (1) and void (3). It is void when the validator's
instrument failed or a required check was not judged (C:44-54; L:2415-2422). A void run does not
count, and the persona harness refunds it. The cost of not having this was measured on VoltChain.
Five persona firmwares had been marked down for a replay mismatch in the validator. Re-judged, two
were complete and three had one real fault each (L:2446-2451).

## 8. Persona sessions

**Harness.** A persona is a language model (DeepSeek V4.1 Flash) with a character sheet: what the
person knows, does not know, their habits and typing pace. It works in a sandbox with the
participant's files, the statement, the twin, a local check and paid hints, and has no web access
(H:60-76). It writes a journal and fills in a questionnaire with the ten SUS statements (H:77-78).
Ten personas exist. One is a red team that attacks the grader, one an instructor who reviews.

**Typing clock.** Model time is not human time, so the harness charges minutes. A block costs its
planned length or its typing time at the persona's pace, whichever is longer (H:36). Paces run
from 20 to 80 lines per 20 minutes (`factory/personas/library/*.yaml`, `lines_per_block`).

**Block allowance.** A block holds at most twice the pace. Above it the twin and the local check
refuse to start, and a block still above it at its end is undone and charged (H:28-36; row 21).

**Overrun.** A session continues past its plan up to a factor of 2.0 (H:36-44; row 20). A record
made before this rule cannot show how close a failed session was.

**What a round measures.** In the records, rounds found defects of the statement (QuakeNet's
hidden rule), contradictions between statement and check (PressGuard's dwell rule cost three
personas 70, 45 and 120 minutes, P/pressguard:36-41), a wrong validator (VoltChain), an oversized
task, and forgeries by the red team. They did not find the deleted lock in HALO: twelve journals
describe the intended repair (L:1152-1154).

**What it does not measure.** Difficulty for a human. That was noted after 23 of 23 sessions
passed without a hint (L:656-659). [results-personas.md](results-personas.md) gives the evidence.

Simulated students have been used to test task descriptions [@nguyen2025synthesizing], and simulated
users to rehearse usability studies [@lu2025uxagent]. The criticism concerns exactly the technique used
here, a capable model prompted to be less capable: [@yuan2026towards], [@scarlatos2026simulated],
[@zhong2025cognitive]. For the questionnaire see the retrospective by the author of the scale
[@brooke2013sus] and, for reading a score, [@bangor2009determining]. The original paper of 1996 was not
opened and is not cited.

## 9. How findings were checked

Workers wrote most changes; a reviewer accepted them after own runs on draws the worker had not
used, with the expected result written down first (for example L:2033-2041 and L:2161-2170, where
two of the seven predictions were wrong). Workers' goal checks failed as instruments too. Some
passed work that had measured nothing because they looked only for run ids (L:95-96), and one
pattern counted "0 failed" as a failure (L:99). The lesson is the same as for the grader: a check
has to be tested on a case it must reject.
