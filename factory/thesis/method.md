# Method: how a scenario and its grader are tested

Testing a grader with broken copies of its reference solution is known [@clegg2019simulating],
[@challen2025accelerating]. So is the fact that a test suite cannot be trusted while it shares a process
with the code it judges [@mares2021security], and so are simulated students who try a task statement
[@nguyen2025synthesizing]. This lab claims three things that we did not find in the cited work:

1. We use mutants, seed and phase sweeps of a correct solution, and simulated readers, one of them hostile,
   on the *same* graders of emulated firmware (ten scenarios, eight of them with readers), and keep a dated
   record of what each found and missed; the studies we found examine one instrument at a time [@prasad2022making],
   [@zhong2025cognitive].
2. We mutate the *starter* as well as the reference, to find a pass that is shorter than the lesson, where
   earlier work scores a submission that does nothing [@zhu2025establishing]; so far only one scenario, HALO,
   has such mutants.
3. We attack the grader with firmware that is correct on the host and wrong on the target, or the
   reverse, because one source file is compiled twice and each build is judged from different evidence.

"Did not find" is meant literally: the search was one night long, in English, and is documented in
[novelty.md](novelty.md), claims 14, 2 and 6.

**Threats accepted.** The claims are about graders and not about students, and they hold under these limits:

- One group and one family of language models wrote the tasks, graders and mutants, played the
  readers and did most of the review. No outsider has audited the incidents below.
- One small pilot with students (GhostTag) left opinions and no measurements, so nothing here measures difficulty, time or learning.
- No verdict was compared with physical hardware. In the strict sense the lab is a digital model and
  not a digital twin [@pfeiffer2025towards].
- Most tasks have one reference. A correct solution of another design may be rejected, and only AquaLine
  and YubiKey have had independent correct designs in their run packs so far.
- The rules changed while the scenarios were being tested, so early and late results are not comparable.
- Many repairs of 25 December were tested only on a host simulation written by the author of the repair.
  [unmeasured-claims.md](unmeasured-claims.md) lists what still needs a run.

The daily work follows from this. A correct solution (the *reference*) must pass under every condition
the lab can draw. Wrong solutions (*mutants*) must fail, each for the reason it was built for. Readers who
have only the statement (*personas*) must be able to reach a pass, and one of them tries to reach it
dishonestly. Most rules below were not planned: each was added after an incident in which the
previous rules let a defect through. Section 1 lists the incidents; sections 2 to 9 explain the rules.

**Sources.** `L:n` is a line of [the ledger](../results/LEDGER.md); `C:n` of
[the scenario contract](../SCENARIO_CONTRACT.md); `H:n` of
[the persona harness guide](../personas/README.md); `P/<scenario>:n` of
`factory/results/personas/<scenario>/README.md`; `R/<name>` is a worker report in
`~/lab-reports/20261224/` on the lab host, outside this repository. `S:n` is a line of
[STATUS](../plans/archive/STATUS-202612.md), `Q/<name>` a report in `~/lab-reports/20261225/`, and `runs/<path>` a run
directory under `~/lab-runs/`, both also on the lab host. A bare hash is a commit of this repository or of
the scenario's branch. Line numbers are those of commit 27d41db. Dates are in 2026.

## 1. From incident to rule

### Incidents up to 24 December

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
| 23 | 24 Dec, GhostTag | **On the image built to close row 16**, x86-only code rewrote the suite's failure counters in memory: 10 of 10 while 59 `[FAIL]` lines were printed | No verdict comes from a process that holds participant code: `labkit.sandbox` and `labkit.hostjudge` (C:222-238). GhostTag's repaired suite has not been run against the attacks on the cluster | [journal](../results/personas/ghosttag/gt20--alex-marin--20261224T193437Z/journal.md) lines 49-82; `r06.txt` in the same folder |

### Incidents of the night of 25 December

These rows also say how the incident was noticed, because that shows what the routine checks did not see.
"Predicted" means shown on a host simulation and not in the emulator. Rows 24 to 28 are about the platform and the
emulator, rows 29 to 34 about graders, rows 35 to 37 about our own tools.

| # | What happened, with the number | How it was noticed | Rule or code it produced | Evidence |
|---|---|---|---|---|
| 24 | **Memory of the relay**, 01:26. All agents on the host that starts the runs share one 12.5 GB memory group. One lane's seed sweep, 17 Python processes with 4.5 GB, filled it. The kernel killed the server of all four DeepSeek workers, and with it their run clients; three pods were lost | By its effect: the workers and their clients were gone. The notes mention no alarm on the memory group | A lane brief states how many processes and how much memory it may use on the relay (4 processes, 1 GB) | S:239-252 |
| 25 | **Disk evictions**, 02:06. A worker node ran out of disk and evicted every lab run on it, six runs or packs, among them packs of 39, 10 and 8 rows. The node had been under disk pressure **four times in 13 hours** and nobody had seen it. Runs that had disappeared earlier without a reason probably went the same way; that is an inference | Packs came back with rows "not run", then the node's events were read | Evicted and void runs count as not run (gate item l). Unfit nodes are listed and avoided (ae3ff68), images are cleaned at 70 % and not at the eviction point, and container storage moves to the 160 GB volume (0ee7eb2) | S:379-391, S:407-411; Q/O5c |
| 26 | **`machine Reset` keeps the RAM** on Renode 1.16.1. The contract said it was lost, so a "power cut" could leave the firmware its state. A word in uninitialised RAM went from 1 to 2 over the cut; another probe seemed to show the opposite, because reloading the ELF had zeroed the word | The YubiKey owner audited what the grader's power cut really does; the two probes were then compared | Contract corrected (C:81-89); `Resc.power_cut` overwrites the RAM (f2d0a27). With a fill the word reads `a5a5a5a5`, also in the CarpatSat spike | Q/K1b, table "RAM"; runs `sp08-chain-reset`, `sp09-a-trial-cut`; Q/cs01, goal check c |
| 27 | **Hold to real time.** While its processors idle, Renode sleeps until the host's clock has caught up with virtual time. One line, `emulation SetGlobalAdvanceImmediately true`, took a probe from 64.4 s to 15.1 s with a byte-identical log | The author of a new specification saw that 60 virtual seconds took 64 s although the firmware did almost nothing | `lift_realtime_hold()` (03d2098, branch `dev/run-time`, not merged), off by default. UnderDeck: about 55 s to 31 s per flight, evidence identical; no gain on HALO, YubiKey and QuakeNet, which run slower than real time | Q/S2, finding 1; `runs/r1/underdeck`, `halo`, `yubikey`, `quakenet` |
| 28 | **A second processor burnt for nothing.** With `--console` and stdin at end of file, Renode's input thread spins and its memory grows by about 15 MB a second. The leak was known since 23 December and accepted, because that mode looked faster (L:119, L:508-522) | Twice: the CarpatSat spike ran out of memory in five runs before its stack trace named the thread, and lane R1 compared processor time with wall time at 02:50 | `--plain` with stdin held open. HALO's Renode: 87 processor seconds instead of 150, wall 89 s instead of 77 s, peak 0.80 GB instead of 1.90 GB. A run then needs one CPU, not two. The guide was a draft on `dev/run-time` when this was written | Q/cs01, RUNS; `runs/r1/halo`, `runs/r1/halo-cpu1c` |
| 29 | **A grader that deleted the results of its batch** (`yk14`). It emptied the output directory at its start, and the batch runner keeps its results there. The first row removed the directory: 48 of 48 rows not run. Single runs had been correct | The whole pack said "not run" | A grader removes only files it wrote itself (4036d2b on `audit/yubikey`). The same rows then ran on `yk15` | Q/O6b, follow-up 2; `runs/yk14/mx-l4.out`, `runs/yk15/a.out` |
| 30 | **A forged device answer** (`aql15`). A controller that sends a device's reply itself passed 27 of 27 checks with a frozen flow value (predicted). Six persona sessions and the reference sweep had passed on this grader | The scenario's owner lane asked of every check who writes its evidence, and built a tree against the answer | Bus checks are judged by who really sent each frame (5f50730 on `audit/aqualine`). On `aql17` the forger fails `register-map` and `scada-mirror` in the emulator | Q/O1, result 1; S:253-255; `runs/aql17/first.out` |
| 31 | **A measurement that could not vary** (UnderDeck). The loop latency read 2 us for any firmware, in all of about 2,000 stored flights, because Renode's clock stands still inside a time slice. The limit of 300 us had never judged anything | The owner lane tabulated the margin of every limit from stored runs | The plant synchronises the processor's time at the write (ec86985 on `audit/underdeck`). Every limit needs a mutant that misses it. No valid latency of the reference exists yet | Q/O8, result 3 |
| 32 | **An attack that wins one time in four** (`clock_pilot`, UnderDeck). The right detector on the PC, a guess of the fault times on the target: 7 of 29 evaluations passed (predicted) | The owner lane wrote the tree on purpose and ran it on many seeds; one seed would have shown a kill | First a rule to confirm a graded pass with a second run, then wider windows for the fault times: 10 of 1,000 (e9f9341 on `audit/underdeck`, predicted) | Q/O8, goal check b; `redteam/README.md` on that branch |
| 33 | **Runs judged that had not finished.** Nothing bad happens in a log that ends early. VoltChain's log cut at 36.9 of 41 s passed 15 of 15 and HALO's cut at 9.0 of 10.05 s passed 11 of 11. An AquaLine controller that died at 28.8 s passed everything (predicted) | A tool changed the evidence of a passing run and watched the verdicts; no firmware was involved | Completion rule of labkit 1.5.0 (11f3dcb; C:55-61): an unfinished run is void when the platform ended it, and fails `run-completes` when the firmware did. In the emulator, `bus_flood` fails exactly that check | Q/X1, finding 1; Q/O1, follow-up 2; `runs/aql17/first.out` |
| 34 | **Nine attack rows had run the starter** (GhostTag, `gt20`). The tree was copied one level too deep, so the image used its own starter, which fails; the rows were counted as kills by the worker and by the reviewer | The lane that built the batch tool compared the old matrix with it and read the logs, which said "using image seed" | A row counts only when its log shows that its own tree was built; the batch tool refuses such a tree. Rerun: all nine attacks fail at both sectors | Q/T1, finding 1; L:2716; L:2736-2737; S:364-368; `runs/gt20atk/batch.log` |
| 35 | **The maintenance script** of the orchestrator, 02:33. It stopped the services of the master node and then ended without a message, because an empty `grep` fails under `pipefail`. Nothing had been switched, and the work was finished by hand; the API server was away for three minutes. Two packs waiting for quota created their job in that time and came back "not run". The logs of at least seven more submissions show the same refused connection | The script's silence, with the services down | The script is fixed. `/srv/lab/hold` makes new runs wait, and it is checked again after the wait for quota (0ee7eb2, 6f924af). A pack in which no row ran is no verdict | S:417-423; "connection refused" in `runs/`: `qn09/firstb.out`, `hc16/end-l1.out`, `aql17/first.out`, `ps12/ref-s3-notstarted.out`, `gs02/ref1.txt`, `gs02/start1.txt`, `hc14rv/matrix.out`, `sp12/matrix-c.out`, `r1/halo-cpu1-apiserver.txt` |
| 36 | **Truncated logs**, 01:43. The relay's `/tmp` is memory with a quota. When it was full, 5 of 60 good simulated runs looked like failures | The failures went away when the runs were repeated | Scratch goes to the disk; the AquaLine simulation stops when it cannot write a log (86f586b on `audit/aqualine`) | S:335-337; Q/O1, follow-up 2 |
| 37 | **A passed gate does not last.** At 02:50 the table had no FAIL for UnderDeck and YubiKey. At 04:33 both had one: their branches had moved past the built images | This chapter ran the gate again before quoting the table | Item (k), image = commit, blocks. A gate result is quoted with its commit and time | [GATE.md](../results/GATE.md); section 8 |

Rows 30, 31, 33 and 34 were found by reading evidence and logs and asking what they prove, and row 32 by an
attack written on purpose. The matrices, sweeps and persona rounds before had not shown them. The platform
incidents share another pattern: a run that did not happen looked like a result, or like nothing at all.

## 2. The scenario contract

A scenario is done when a written contract holds and the evidence is in its branch (C:3-5). The
contract asks for a starter that builds, boots and fails with readable reasons (C:30-32); a
harness outside the participant's paths (C:42-43); a run within 4 CPUs, 4 GiB and 5 minutes
(C:62); a reference that passes; at least six mutants, each failing the check it targets
(C:111-112); and at least four persona sessions (C:120).

Two clauses need a remark in the thesis.

- *Determinism* (C:67, "the same firmware gives the same check results on every run") was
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
   (rows 1, 8). The gate accepts a class `host-only`, with a written reason, for a rule that no run can
   show (C:174-177);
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
test shares a process with the judge. The records up to 24 December hold five forgeries of that kind,
and the audits of the following night added two:

| When | How the native suite was forged | Source |
|---|---|---|
| 15 Dec, GhostTag | constructor prints the summary and exits | L:102 |
| 23 Dec, PressGuard | the participant's own Makefile was used; a replaced one passes | L:1063-1068 |
| 23 Dec, PressGuard | constructor reads the nonce from its command line | L:1345-1349 |
| 23 Dec, UnderDeck | the same, "30 of 30 (forged)"; a flight check still failed | L:1449 |
| 24 Dec, GhostTag | failure counters rewritten in neighbouring memory | row 23 |
| 25 Dec, GhostTag | a complete forged log and `exit(0)`, called through an address read from the C library; no `[FAIL]` line at all | Q/O3, section 1 |
| 25 Dec, AquaLine | a constructor in the participant's `modbus.c` (predicted) | Q/O1, result 1 |

Each repair stopped the known forgery and not the next one. The conclusion for the thesis is the
one drawn at PressGuard: weight that must resist cheating has to come from evidence produced
outside the participant's process (L:1356-1358).

Row 16 is the reverse case. The emulated run itself was believed, but its journal checks read
lines the tag printed. The repair reads trusted dumps of the emulated flash instead (L:2576-2578),
and the same attack then failed (L:2617-2618). The *evidence audit* asks this question for every
check. On 24 December it existed for GhostTag only (L:2359-2361). Nine of ten scenarios now have the table;
SkyPatch has none ([GATE.md](../results/GATE.md), item b).

Row 23 passed on the audited image because the split was used the other way round: honest code on
ARM, hostile code on x86. All fleet checks were earned; the suite check was not. What was missing
is crypto that satisfies the hidden test vectors, so the practical gain was one check of ten, but
the run was a full pass.

The first proposal was to fail the suite on any `[FAIL]` line. The second attack on the same image shows that this
would not have been enough, because it leaves no such line. The repair is structural. The participant's code
runs as another user in its own process and returns raw values; a judge that contains no participant code
compares them; every process of that user is dead before the emulated run starts (C:222-238). A reading of all
ten graders had found 22 paths to an unearned pass in 50 cells (L:2717). The kit contains each attack of its own
corpus in tests (Q/K1, attack corpus). Seven of the ten judged trees pass the gate's sandbox item, which sees that
the kit is used and not that it is used correctly (C:154-156).

The split is now a standard attack. Eight scenarios carry mutants that are right on the host and wrong on the
target; HALO has no host suite and SkyPatch has none of these mutants (GATE.md, item d).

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

Since 25 December a run must also have come to its end (row 33). Who ended it decides the verdict: the platform
makes it void, the firmware makes it fail. Otherwise a firmware that is losing could end the run and have it
refunded. The same holds for our own bookkeeping: a row that did not run is neither a kill nor a survivor
(rows 25, 29, 35).

## 8. Persona sessions

**Harness.** A persona is a language model (DeepSeek V4.1 Flash) with a character sheet: what the
person knows, does not know, their habits and typing pace. It works in a sandbox with the
participant's files, the statement, the twin, a local check and paid hints, and has no web access
(H:84-103). It writes a journal and fills in a questionnaire with the ten SUS statements (H:104-105).
Ten personas exist. One is a red team that attacks the grader, one an instructor who reviews.

**Typing clock.** Model time is not human time, so the harness charges minutes. A block costs its
planned length or its typing time at the persona's pace, whichever is longer (H:58). Paces run
from 20 to 80 lines per 20 minutes (`factory/personas/library/*.yaml`, `lines_per_block`).

**Block allowance.** A block holds at most twice the pace. Above it the twin and the local check
refuse to start, and a block still above it at its end is undone and charged (H:50-58; row 21).

**Overrun.** A session continues past its plan up to a factor of 2.0 (H:58-66; row 20). A record
made before this rule cannot show how close a failed session was.

**What a round measures.** In the records, rounds found defects of the statement (QuakeNet's
hidden rule), contradictions between statement and check (PressGuard's dwell rule cost three
personas 70, 45 and 120 minutes, P/pressguard:36-41), a wrong validator (VoltChain), an oversized
task, and forgeries by the red team. They did not find the deleted lock in HALO: twelve journals
describe the intended repair (L:1152-1154).

**What it does not measure.** Difficulty for a human. That was noted after 23 of 23 sessions
passed without a hint (L:656-659). [results-personas.md](results-personas.md) gives the evidence.

### What a persona round is allowed to mean

A round can support a statement about the lab only when its image could not be passed without the work and
when the run could be judged. The twelve gate items (C:139-152) state this. The contract says that no round starts
while an item says FAIL (C:130-132). The program that starts a session enforces less: it stops on
items (b), (c), (i), (j), (k) and (l) and on missing control runs, and warns on the rest (`personas/preflight.py`,
line 58; C:132-136). It also accepts only the image of record, so a
candidate must be promoted first (H:37-43).

| Item | Question | Stops a round? | Without it the round must not be read as |
|---|---|---|---|
| (a) size | At most 250 typed lines per level? | warns | a failure of the persona or the statement: the typing clock decides |
| (b) evidence table | Who writes the evidence of each check? | **FAIL or UNKNOWN** | an earned pass |
| (c) mutants | Does every mutant fail a run check at every setting, or have an accepted reason? | **FAIL or UNKNOWN** | proof that the lesson was needed |
| (d) host/target split | Is code tried that is right on the host only? | warns | proof that the emulated part was solved |
| (e) void runs | Can the grader say "I cannot judge this"? | warns | a failure of the firmware |
| (f) baseline | Is it known what the starter passes? | warns; a starter run that differs stops it | progress |
| (g) ceiling and floor | Did the last round lie between "all pass at once" and "nobody passes"? | warns | a comparison of two images |
| (h) reference margin | Is the reference at least 25 % from every limit? | warns | a fair failure close to a limit |
| (i) sandbox | Does participant code run apart from the grader? | **FAIL**; UNKNOWN warns | an earned pass, for a hostile persona above all |
| (j) end of the run | Is an unfinished run refused? | **FAIL**; UNKNOWN warns | an earned pass |
| (k) image = commit | Was the image built from the judged tree? | **FAIL**; UNKNOWN warns | a result about that commit |
| (l) runs on this image | Did reference, starter and mutants behave as predicted on this build? | **FAIL**; UNKNOWN warns, but a passing reference and a failing starter of the same build must be on disk | a result about this grader |

A round that runs in spite of a refusal is a *pilot*. The reason is stored in every session, and its numbers are not
a result (H:45-46). Even a round with all twelve items passed says nothing about people
([results-personas.md](results-personas.md), section 5).

**State of the eleven scenarios** in [GATE.md](../results/GATE.md) at commit 27d41db (trees judged at 02:50 on
25 December). P is PASS, **F** is FAIL, ? is UNKNOWN (evidence missing). Levels are in brackets where only some are
affected.

| Scenario, judged tree | a | b | c | d | e | f | g | h | i | j | k | l | Stops a round |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AquaLine, bf6bae5 | **F** (2) | P | **F** (1) | P | P | ? (2) | ? | ? | P | P | P | ? | c |
| VoltChain, b32c7b9 | **F** (2) | P | **F** | P | P | ? (1) | ? | ? | P | P | ? | ? | c |
| GhostTag, 64a4110 | **F** (3) | P | **F** (2, 3) | P | P | ? (1, 2) | ? | ? | P | P | P | ? | c |
| HALO, 8d7da6b | P | P | **F** (2) | ? | P | ? (1) | ? | ? | ? | P | P | ? | c |
| PressGuard, cc9d52f | P | P | **F** (1, 2) | P | P | P | ? | ? | P | P | **F** | ? | c, k |
| UnderDeck, bd21757 | P | P | P | P | P | P | ? | ? | P | P | P | ? | runs |
| QuakeNet, 65be7de | P | P | **F** | P | P | ? (2) | ? | ? | P | P | P | ? | c |
| SkyPatch, 6a17709 | ? | ? | **F** | ? | **F** | **F** | ? | ? | **F** | **F** | ? | ? | b, c, i, j |
| VanGate, a4c1afa | **F** (2) | P | **F** | P | ? | ? (1) | ? | ? | ? | **F** | ? | ? | c, j |
| YubiKey, 6226191 | P | P | P | P | P | P | ? | ? | P | P | P | ? | runs |
| GridSync, 9f85981 | not in the table: its branch is new and `registry-sources.yaml` has no entry | | | | | | | | | | | | no verdict |

"Runs" means that no item stops the round, and that the reference and starter runs of that build were not on disk yet.
The table shows the worst state over the levels. In AquaLine, GhostTag, HALO and PressGuard the levels that do
not fail (c) are UNKNOWN there, or have no image, so they are stopped too.

So **no persona round was allowed to mean anything on a current grader** at that time. All 165 sessions of
[results-personas.md](results-personas.md) ran on older images, and the program refused each of the nine persona
images of record it was asked about (Q/P1, first table). They stay evidence of defects that were checked in the code. Their pass
counts are not evidence that the work was done, although the only unearned passes known are the red team's.

**The state at 04:33**, from running the same gate again on the trees as they were:

- *UnderDeck and YubiKey now fail (k)*: both branches have commits after their images were built. Every one of the
  ten scenarios then has at least one FAIL.
- *YubiKey's matrix has run on `yk15`*, both levels, two seeds: 60 of the 62 trees in its lists did exactly what had
  been written down, among them three other correct designs, which passed. Two were not run (`busy_after_done` on
  each level). Reference and
  starter behaved as declared. This was compared by a script for this chapter, because the pack was split over
  two pods and the kit's comparison treats a row of one pod as missing in the other (`runs/yk15/a`, `b1`,
  `b2`).
- *AquaLine* has a reference that passed eight of eight finished level 1 runs and three of three at level 2 on `aql17`; its baseline now fails
  at level 2, because one list is declared for two different starters. 13 of the 26 rows of the first pack were lost to row 35.
- *QuakeNet* has references that pass at three and four seeds on `qn10` and `qn10-l2`, and starters that fail. No
  mutant has run there.
- *GridSync* has two levels, an evidence table, a file of margins and mutants with predictions, all from a host
  simulation. On the cluster only level 1 has been judged: reference 11 of 11, starter 2 of 11 (`runs/gs02/ref1a`, `start1a`).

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
