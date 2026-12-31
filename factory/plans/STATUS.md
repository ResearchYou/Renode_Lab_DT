# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 11:48

## Clock

| What | When |
|---|---|
| FEP owner token | **ended 31 Dec 11:24**; only the owner can mint one. Until then no DeepSeek worker and no persona round |
| Workers now | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each as soon as it fits beside everything started; `.reserve` is "5400 3" (memory, CPU; two workers' pods). Running: UnderDeck `ud16` (`d950737e`, level 1 left), QuakeNet `qn25` level 2 (`c9089549`), CarpatSat `cs19` (`2ac7fe43`, 133 rows). Waiting, in this order: VanGate `vg12` (`cb817b8c`), SkyPatch `sp21` (`2b1ee8b3`), `qn25` level 1, HALO `hc25` (`1fddf450`, 222 rows), GhostTag `gt28` (`7306b117`, 213 rows, about 20 pod hours), VoltChain `bms17` (`fd08f3f5`, 432 rows, about 36 pod hours), PressGuard `ps23` (`31162ad4`) | |
| `ss04b` (`w302`, step 3 on) | SlideStage: the pod runs P1 to P10 of the grader (`234f3b16`); `~/lab-wt/slidestage-scn` | 13:05 |
| `cl07b` (`w296`, step 2 on) | CargoLog: the two images, budgets, never-sleeping rows (`df05f4d1`); `~/lab-wt/cargolog-scn` | 13:05 |
| `factory-ss05study` | SlideStage's host model, 2 x 1000 seeds a level with the wider limits (deadline and stopping distance 1.5 times the ideal); output `~/lab-runs/ss05-study/outb`; then the margins table of its SPEC, and `stage.py` goes into `~/lab-wt/slidestage-scn` after `ss04b` | about 12:40 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w309`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Review `ss04b`, `cl07b`** as they come back: diff, tests, commit, push. **labkit 1.9.0** is merged (`eaea26e9`) and has its base image (`kit1.9.0`, self-test and 328 tests as root); `w305-uv19` part B is next (UndaVerde takes the limit first).
2. **Flights as they end**: `ud16`, `qn25`, `cs19`, `vg12` (its margins file still says limit 300), `sp21`, `hc25` (then HALO's entry in `pack-commands.yaml`, draft in `~/lab-reports/20261226/pk-halo.md`), `gt28` (compare with `tests/mutations/run_mutations.sh compare`: two EXPECTED files), `ps23` the same. CarpatSat's old sessions are judged again on `cs19` (`carry_round.py pack --changed`, `~/lab-runs/carry/go.sh`).
   Look for: the sentence about half a plan only where a trusted log has stamps during the run, all 256 KiB filled at a reset, no old copy of the kit in the tree, `end_marker` instead of an own echo.
3. **Sonnet, two at a time, after those two**: `w297-cl08` (CargoLog's statements), SlideStage step 3 (starters, references: `w308-ss05`, needs the new `stage.py` in its tree), `w305-uv19` part B, `w298-qa28` (AquaLine: only the kit step is left).
   The rest of the 1.8.0 wave (GaraVoce, TideMark, ColdGate, TimeCage, GridSync, PinVault, QuietTick, TurnKeeper, SteadyCut) has no other reason for an image yet and takes 1.9.0 at once; the last three carry an old copy of the kit (common brief).
4. **With a new token, rounds first**: PartiSafe `pt01-l1`, `-l2` (its only open gate item; hints and surfaces are ready), UnderDeck `ud16-l1..3` (after `~/lab-runs/ud16mx/PROMOTED`; lines in `~/lab-sessions/logs/rounds-1231.tsv`), then every image promoted since. Then DeepSeek workers again.
5. Sentences for the next images: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid), YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ended today at 11:24; no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
