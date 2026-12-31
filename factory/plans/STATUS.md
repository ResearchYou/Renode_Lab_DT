# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 11:04

## Clock

| What | When |
|---|---|
| FEP engine | healthy (first token 0.3 s with six streams at 09:46) |
| FEP owner token expires | **31 Dec 11:24**; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 11:14 (StackWatch; sessions really take 3 to 15 minutes) |
| Last FEP worker dispatch | 31 Dec 11:04, host-only halves with a limit of 11:20 |
| After the token | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| rounds done today | UndaVerde `uv18` 18 of 18, YubiKey `yk20` 18 of 18 passed |
| `factory-rounds3` | StackWatch `sw19-l1` and `-l2` side by side (`~/lab-sessions/logs/sw19-rounds.sh`), `sessions.max` 3. What does not start by 11:14 waits for a new token, like UnderDeck's three rounds (`rounds-1231.tsv`, after `~/lab-runs/ud16mx/PROMOTED`) | last launch 11:14 |
| `factory-carry` | StackWatch's 23 old firmwares judged again on `sw19` (`~/lab-scratch/carry-sw19.log`) | about 11:40 |
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each when the quota has room; `.reserve` is "5000 3" (memory, CPU), to be lowered after 11:24. Running: PartiSafe `pt01` (`d2ce97fb`, last pod), UnderDeck `ud16` (`d950737e`), QuakeNet `qn25` level 2 (`c9089549`). Waiting, in this order: CarpatSat `cs19` (`2ac7fe43`, 133 rows), VanGate `vg12` (`cb817b8c`), SkyPatch `sp21` (`2b1ee8b3`), `qn25` level 1, HALO `hc25` (`1fddf450`, 222 rows), GhostTag `gt28` (`7306b117`, 213 rows, about 20 pod hours), VoltChain `bms17` (`fd08f3f5`, 432 rows, 36 pod hours), PressGuard `ps23` (`31162ad4`, 100 pod hours) | |
| `ss04a` (`w302`, steps 1 and 2) | SlideStage's grader and its host tests; `~/lab-wt/slidestage-scn`, no pods; the runs P1 to P10 go to Sonnet | 11:20 |
| `yk21` (`w306`) | YubiKey's sentences after the rounds; `~/lab-wt/yubikey-l3`, no pods | 11:19 |
| `kt19` part 1 (`w304`) | the probe for labkit 1.9.0: does a monitor line read each machine's instruction count exactly and repeatably; `~/lab-wt/kit-busy`, one pod | 11:14 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w307`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Review `kt19` part 1, `yk21`, `ss04a`** and later workers as they come back: diff, tests, commit, push, matrix into the list of flights. Look for: the sentence about half a plan only where a trusted log has stamps during the run, all 256 KiB filled at a reset, no old copy of the kit in the tree, `end_marker` instead of an own echo.
2. **Flights as they end**: `pt01` (first images of record: PartiSafe is not in `registry-sources.yaml` or `pack-commands.yaml` yet; margins, design document and hints are written, `5cd3bdc9`; `~/lab-scratch/record-pt01.py REF --write` adds both entries).
   CarpatSat's old sessions are judged again on the new images (`carry_round.py pack --changed`, `~/lab-runs/carry/go.sh`). `ud16`, `qn25`, `cs19`, `vg12` (its margins file still says limit 300), `sp21`, `gt28` (compare with `tests/mutations/run_mutations.sh compare`: two EXPECTED files), `ps23` the same, then their rounds (these need a token).
3. **After 11:24, Sonnet, two at a time, in this order**: `w304-kt19` (parts 2 and 3; labkit 1.9.0: a busy limit in executed instructions; worktree `~/lab-wt/kit-busy`, branch `dev/kit-busy`; before the rest of the 1.8.0 wave gets its images), `w296-cl07` then `w297-cl08` (CargoLog step 4), `w302-ss04` (SlideStage's grader: what `ss04a` leaves, then its pods),
   `w298-qa28` (AquaLine: only the kit step is left). UndaVerde's next image: its texts are in (`fcb6b03e`), the busy limit is part B of `w305-uv19` and follows `kt19`.
   The rest of the 1.8.0 wave (GaraVoce, TideMark, ColdGate, TimeCage, GridSync, PinVault, QuietTick, TurnKeeper, SteadyCut) has no other reason for an image yet; the last three carry an old copy of the kit (common brief).
4. **StackWatch's round on `sw19`**: read it, then its gate item (g). YubiKey's next image takes `yk21`'s sentences and quieter console lines after a cut (three of six took "FLASH WRITE FAILED" for their own fault).
5. Sentences for the next images: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid).
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ends today at 11:24; after that no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
