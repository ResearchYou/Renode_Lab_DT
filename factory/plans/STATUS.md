# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 07:27

## Clock

| What | When |
|---|---|
| FEP engine | healthy (first token 0.5 s with five streams at 07:05) |
| FEP owner token expires | **31 Dec 11:24**; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| After the token | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-chain-f` | AquaLine 2 (`aql27-l2`) once `~/lab-runs/aql27mx/PROMOTED` exists | last launch 09:45 |
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231.tsv` (MedPanel 1, 2, MeterLink 2, 1), each once its matrix is `PROMOTED`; add a line for the next ones. **`~/lab-sessions/logs/sessions.max` is 0 while six workers run: raise it by one for every worker that ends** | last launch 10:20 |
| `factory-aql27` | AquaLine `aql27` (`e9c63996`), the last 243 rows of both levels on 8 pods since 05:27, to about 07:30; result `~/lab-runs/aql27mx/compare-l<n>.txt` | |
| `factory-lk19` | MeterLink `lk19` (`b1831cfe`, 156 rows, one pod a level, out `~/lab-runs/lk19mx`), to about 08:15 | |
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each when the quota has room; `.reserve` keeps 6 GB and 4 CPU for workers and personas, to be lowered after 11:24. To be added: VanGate `vg12`, QuakeNet `qn25`, SkyPatch, UnderDeck, PartiSafe as they are committed, and PressGuard `ps23` (`31162ad4`, 554 rows, 8 pods, 100 pod hours, packs `~/lab-runs/ps23/pack`) last | |
| `factory-uv18` | UndaVerde `uv18` (`5fb8d66a`, 136 rows, two pods a level, out `~/lab-runs/uv18mx`), since 07:26, to about 08:50 | |
| `factory-mp16` | MedPanel `mp16` (`c5a4e9a7`, 166 rows, one pod a level, out `~/lab-runs/mp16mx`), to about 08:20 | |
| `uk18` (`w288`) | UnderDeck on labkit 1.8.0, `~/lab-audit/underdeck`; task `...21691497-f8fa-4924-931c-51dba9866603` | 09:15 |
| `cl06` (`w281`) | CargoLog build step 3: reference, starters, typed lines, margins, `~/lab-wt/cargolog-scn`, 8 pods; task `...1eb700a5-ea64-4af9-b7b5-849fdbf6e892` | 10:30 |
| `pb08` (`w294`) | PartiSafe build step 5, the mutants, flown; `~/lab-wt/partisafe-scn`, 16 pods at most; task `...45c4f28a-b086-4334-924d-1e840eee5630` | 10:35 |
| `ss02` (`w295`) | SlideStage build step 1, `~/lab-wt/slidestage-scn`, 9 pods at most; task `...dc09a38a-62fd-42a7-8b3e-072aed5b058f` | 10:40 |
| `vk18` (`w289`) | VanGate on labkit 1.8.0, `~/lab-audit/vangate`; task `...839e8acf-9a80-4a24-a296-cb3ac9f752a5` | 09:45 |
| `sk18` (`w287`) | SkyPatch on labkit 1.8.0, `~/lab-audit/skypatch`; task `...73f710d0-6403-4152-a956-09f48adc95a4` | 09:10 |

That is six FEP streams, the limit. Briefs `~/lab-reports/20261226/briefs/` (next number `w296`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **The labkit 1.8.0 wave.** Common brief `w283-kit180-common.txt`, one file a scenario, ready to dispatch as streams free up, in this order:
   `w290-yk18k` (YubiKey), `w291-hk18` (HALO), `w292-gk18` (GhostTag), `w293-bk18` (VoltChain). Task
   text as `qk18`'s: read the common file, then the scenario's. The rest (PressGuard, AquaLine, GaraVoce, TideMark, ColdGate, TimeCage, GridSync, PinVault, CarpatSat, QuietTick, StackWatch, TurnKeeper,
   SteadyCut) has no other reason for an image yet; their files are written when they have one. What is not out by 09:00 goes to Sonnet after 11:24.
2. AquaLine `aql27` clean -> margins, INSTRUCTOR and MEASUREMENTS, registry, pack-commands (drop `expected_commit`), old sessions flown again,
   registry and gate rebuilt, **and only then** `touch ~/lab-runs/aql27mx/PROMOTED`, before 09:00.
3. Back from the wave: MedPanel (`mp16` flies; when clean: counts in INSTRUCTOR.md 19 and 35 -> 20 and 36, registry, pack entry, two rounds) and MeterLink (`lk19` flies, 156 rows; when clean: registry, pack entry, two rounds).
4. `uv18` clean -> registry, pack entry, rounds on three levels (owed again: every statement changed). `ps23` the same, on four levels, with its node-log pairs.
5. QuakeNet (`qk18`, reviewed, whole suite running as `factory-qnpt`): commit, push, `qn25` at both levels (247 rows, about 27 pod hours), then two rounds.
   Read `cl06`, `pb08`, `ss02`; commit and push; PartiSafe's image and matrix from the commit.
6. Each scenario back from the wave: read the diff, rerun the tests, commit, push, matrix from the pushed commit, then its round (needs a token).
7. Pack commands: `w276-pk-halo`, `w278-pk-gara` (no pods). StackWatch, SteadyCut, TimeCage, TurnKeeper, QuietTick are in.
8. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
9. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ends today at 11:24; after that no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect and the hang on a CPU abort: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
