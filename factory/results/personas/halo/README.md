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
