# HALO persona rounds

Usability tests of the HALO real-time clinic (`stm32f4-multi/halo-priority-clinic`) with
DeepSeek personas; method in `../../../personas/README.md`. One directory per session
(`summary.json`, `feedback.json`, `journal.md`, one `rNN.txt` per twin run).

## Round 1: level 1 on `hc06-l1` (2026-12-23 11:25Z)

Image `renode-lab/halo:hc06-l1` (halo ab00040: the first image with a real task statement).
Six personas, 180-minute sessions in 30-minute blocks, the seven level-1 hints, FEP DeepSeek
V4.1 Flash from relay. Directories `hc06-l1--*`. A pass is 11 of 11 checks.

| Persona | Clock minutes | Lines | Runs (checks of 11) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | 49 | 197 | 11 | 0 | 3 | 80.0 | 7 | passed, run 1 |
| Andrei Ionescu | 35 | 122 | 11 | 0 | 3 | 75.0 | 8 | passed, run 1 |
| Cristian Neagu (novice) | 30 | 16 | 9, 11 | 0 | 2 | 70.0 | 8 | passed, run 2 |
| Darius Stan (novice) | 30 | 16 | 9, 11 | 0 | 3 | 47.5 | 7 | passed, run 2 |
| Ioana Popescu (novice) | 30 | 24 | 9, 11 | 0 | 3 | 70.0 | 8 | passed, run 2 |
| Sofia Martins | 30 | 26 | 9, 11 | 0 | 3 | 62.5 | 7 | passed, run 2 |

Six of six passed in their first 30-minute block, without a hint; mean SUS 67.5. Four of them
changed 16 to 26 lines: the level-1 fault is one lock (`info_lock` is a semaphore held across
the calibration, so the bus thread waits behind a low-priority thread), and the report's
per-window latency points at it. The two experienced personas changed 122 and 197 lines
because they also repaired the level-2 faults (lock order, work in the ISR), which this image
does not exercise: they believed they were on level 2.

Claims checked against the code (halo ab00040):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The report says `variant=level1` while `prj.conf` says `CONFIG_HALO_LEVEL=2` | Ana, Andrei, Cristian, Sofia | **Real**: `firmware/prj.conf:14` is 2 in both images; `run_eval.sh` overrides it with the image's level on the command line | hc-07: the image build writes its level into the seeded `prj.conf`, and the statement's first lines say which level this session runs |
| Level 1 is one changed lock type: "two submissions and done" | Cristian, Darius, Ioana, Sofia | Real, and by design (one fault for a course lab), but the manifest says difficulty 4 and 180/120/60 minutes for the scenario as a whole | hc-07: `estimated_minutes` and difficulty per level in `scenario.yaml`; level 1 measured here at 30 clock minutes for every novice |
| `u24`, `cdeg` and CAL are used before or without a definition | Sofia | Real: lines 43 and 59 of problem.md; CAL appears in the plan before the command table | hc-07: three glossary lines, CAL expanded at first use |
| Too much statement before the one thing that matters | Darius (SUS 47.5) | Real for level 1: 224 lines for a one-lock fix | hc-07: a five-line "what this level asks, where to look first" box at the top |
| No note that a Zephyr semaphore has no priority inheritance | Ana, Andrei, Darius | That is the lesson of the level; saying it in the starter gives the answer away | none in the starter; it is hint 3's subject |
| Show lock holder and waiter in the report | Cristian | A real improvement of the report: the TRACE reply already carries lock wait/take/give events | idea for the report (per-window "who held what"), after hc-07 |
| A single-count `sync_tick` semaphore loses wakeups during the stall, so latency stays at 10.4 ms after the first CAL | Sofia | Plausible from the starter (binary semaphore); not verified here | check when level 2 gets its round |

What this says about the lab, and about the method: three scenarios in a row (YubiKey,
GhostTag, HALO) now have rounds where every persona passes and none takes a hint. The
sessions are good at finding unclear text, misleading configuration and grader holes (each
round produced several verified ones), but they do not measure difficulty for a human novice:
a DeepSeek "first-year student" reads 224 lines and three source files in one block and spots
a priority inversion. Difficulty and time estimates in the manifests therefore stay estimates
until humans try the labs; persona clock minutes are a lower bound.

## Round 2: level 2 on `hc07-l2` (2026-12-23 12:00Z)

Image `renode-lab/halo:hc07-l2` (halo after hc-07: the level is in the seeded `prj.conf`, in
`LEVEL.md` and at the top of the statement). The same six personas, 180-minute sessions in
30-minute blocks, all 14 hints. Directories `hc07-l2--*`. A pass is 11 of 11 checks.

| Persona | Clock minutes | Lines | Runs (checks of 11) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | 46 | 185 | 7, 10, 11 | 0 | 3 | 77.5 | 7 | passed, run 3 |
| Andrei Ionescu | 30 | 86 | 11 | 0 | 2 | 75.0 | 8 | passed, run 1 |
| Cristian Neagu (novice) | 30 | 60 | 7, 11 | 0 | 3 | 77.5 | 8 | passed, run 2 |
| Darius Stan (novice) | 142 | 142 | 7, 8, 11 | 0 | 3 | 55.0 | 7 | passed, run 3 |
| Ioana Popescu (novice) | 30 | 27 | 7, 11 | 0 | 3 | 55.0 | 7 | passed, run 2 |
| Sofia Martins | 30 | 18 | 7, 11 | 0 | 3 | 75.0 | 7 | passed, run 2 |

Six of six passed without a hint, mean SUS 69.2. Nobody doubted the level this time (round 1:
four of six), so hc-07 did its job.

The finding of the round is in the "Lines" column. Level 2 is specified as three bugs (B1
priority inversion on `info_lock`, B2 the logbook lock-order deadlock, B3 command execution
in the halolink interrupt handler). Sofia passed 11 of 11 with 18 changed lines and Ioana
with 27: `info_lock` becomes a mutex, the long calibration moves out of the locked region
(and, for Sofia, `sync_tick` counts more than one pending SYNC). Neither touched the lock
order or the interrupt handler. Ioana wrote that she could not see why the ISR work mattered
"since it did not fail in my run".

Claims checked against the code (halo after hc-07):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| Level 2 passes with only B1 repaired (mutex plus a short critical section); B2 and B3 are still in the code | Sofia's and Ioana's final firmware (`diff` of their workspace against the surface) | **Real, and the scenario's own mutation table already says so**: `trusted/mutations/EXPECTED` lists `deadlock_fixed_only L2 FAIL: none` and `no_lock L2 FAIL: none`. "Mutation matrix 9/9" meant the runs match that table, not that every mutant dies | hc-08: for each of B1, B2, B3 a mutant "reference with only this bug put back" must fail a check, and `no_lock` (no protection of the shared snapshot) must fail `hk-consistent`; change the trusted plan or add evidence until they do, reference still 11 of 11 |
| `firmware/Kconfig` help text names the three bugs | Andrei (worst moment), Sofia (used it) | **Real**: lines 11-14 list B1, B2 and B3 with their places | hc-08: neutral help text |
| The 10.4 ms latency that stays after the first CAL is a one-frame SYNC backlog, not lock hold time | Cristian, Ana, Sofia (rounds 1 and 2) | Real: `sync_tick` is a binary semaphore (`K_SEM_DEFINE(sync_tick, 0, 1)`), so SYNCs that arrive during the stall are lost and the scheduler stays one frame behind. It is part of the starter's behaviour and nowhere in the statement or hints | hc-08: one hint about it (not in the statement) |
| The report should say which lock or thread was active at the first late HK | Ana, Darius, Ioana, Cristian (four of six; also round 1) | A real improvement: the TRACE reply carries lock events but only for the last 64 | idea after hc-08: lock holder per late window in the report |
| `param_crc` ordering between a PARAM_SET just before a SYNC and the HK that follows is not stated | Ana | Real: the uplink check expects the HK to include PARAM_SETs acked before the SYNC; the statement gives the rule in half a sentence | hc-08: one sentence with an example |
| Abbreviations (HK, BC, FC, CAL, ISR) only in the glossary | Sofia | Minor | hc-08: expand at first use |

What this says about the lab: usability is fine at both levels; the weakness is again
validity. HALO's level 2 does not make the participant find two of its three bugs, and the
project's own mutation file recorded that as "expected". From now on a mutation table counts
as passed only when every mutant that puts a specified bug back fails a check; survivors are
listed as defects.
