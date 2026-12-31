# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 09:16

## Clock

| What | When |
|---|---|
| FEP engine | healthy (first token 1.2 s with six streams at 09:13) |
| FEP owner token expires | **31 Dec 11:24**; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 10:20 |
| Last FEP worker dispatch | was 31 Dec 09:09; a worker's limit is at most 10:50 |
| After the token | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231.tsv`: `uv18-l1` runs since 09:13, then `-l2`, `-l3`; UnderDeck 1 to 3 once `~/lab-runs/ud16mx/PROMOTED` exists (probably with a new token). **`~/lab-sessions/logs/sessions.max` is 1 with five workers: raise it by one for every worker that ends and is not replaced (at most 4)** | last launch 10:20 |
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each when the quota has room; `.reserve` is "5000 3" (memory, CPU), to be lowered after 11:24. Running: YubiKey `yk20` (`abc941b3`), `uv18s` (18 further seeds of UndaVerde's reference). Waiting: UnderDeck `ud16` (`d950737e`), QuakeNet `qn25` level 2 (`c9089549`), VanGate `vg12` (`cb817b8c`), SkyPatch `sp21` (`2b1ee8b3`), `qn25` level 1, PressGuard `ps23` (`31162ad4`, 100 pod hours). PartiSafe goes before `ps23` once committed | |
| `factory-ss02y` | SlideStage's 44 rows at the 20 us quantum, two pods; judge with `~/lab-scratch/ssjudge.sh` | |
| `pb08` (`w294`) | PartiSafe build step 5, the mutants, flown; `~/lab-wt/partisafe-scn`; task `...45c4f28a-b086-4334-924d-1e840eee5630` | 10:35 |
| `hk18` (`w291`) | HALO on 1.8.0, `~/lab-wt/halo-sandbox`; task `...aea703e44-6eb0-4a56-beff-28b48510d3aa` | 10:45 |
| `gk18` (`w292`) | GhostTag on 1.8.0, `~/lab-audit/ghosttag`; task `...76d7d3f2-1132-47fa-8b6d-0e9f6224e7cc` | 10:45 |
| `bk18` (`w293`) | VoltChain on 1.8.0, `~/lab-audit/bms`; task `...0844e6f6-f68c-4ddd-913d-15936893a502` | 10:45 |
| `sw18` (`w299`) | StackWatch: no RAM that survives a reset, 1.8.0; task `...e97cf8a8-57ff-4a36-84d8-f581c0cc4a1e` | 10:45 |

Five workers and one persona session: six FEP streams, the limit. Briefs `~/lab-reports/20261226/briefs/` (next number `w303`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **SlideStage step 1**: judge `ss02y`, put its logs into `tests/data`, tests, commit and push `~/lab-wt/slidestage-scn` (`stm32f4/slidestage`, nothing committed yet). Step 2, first half, is briefed (`w301-ss03`: host suites, check table, void rules, no pods);
   then the grader (`w302-ss04`), then the references in C with the accepted `periodic_timer`.
2. **Review the workers as they come back**: diff, tests, commit, push, matrix into the list of flights. `hk18`, `gk18`, `bk18` began before the common brief said where the sentence about half a plan is true (a trusted log with stamps during the run, or pace marks): check it.
3. `yk20` clean -> images of record `yk20-l2`, `-l3`, `-l4` (one pack directory a level), margins, record, pack check, gate. `uv18s` clean -> `tests/margins.py`. `ud16`, `qn25`, `vg12`, `sp21`, `ps23` the same, then their rounds (these need a token).
4. **After 11:24, Sonnet, two at a time, in this order**: `w300-cs18` (CarpatSat: RAM that survives a reset), `w296-cl07` then `w297-cl08` (CargoLog step 4), `w301-ss03` (SlideStage step 2), `w298-qa28` (AquaLine, six sentences), `w276-pk-halo`, `w278-pk-gara` (pack commands, no pods).
   The rest of the 1.8.0 wave (GaraVoce, TideMark, ColdGate, TimeCage, GridSync, PinVault, QuietTick, TurnKeeper, SteadyCut) has no other reason for an image yet.
5. Sentences for the next images: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's R8 should say that a final short fragment is allowed.
6. Audited 31 Dec 09:14: no scenario of record is hurt by the platform's 10 MHz timers (only SteadyCut uses one, and its plant reads the duty registers), and none has a limit near the 100 us quantum (the nearest is SteadyCut's 200 us
   of a wrong bridge pattern, where the reference's worst over 20 draws is 25).
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ends today at 11:24; after that no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
