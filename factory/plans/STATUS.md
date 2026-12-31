# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 07:16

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
| `factory-aql27` | AquaLine `aql27` (`e9c63996`), the last 243 rows of both levels on 8 pods since 05:27, to about 07:30; result `~/lab-runs/aql27mx/compare-l<n>.txt` | |
| `factory-lk19` | MeterLink `lk19` (`b1831cfe`, 156 rows, one pod a level, out `~/lab-runs/lk19mx`), to about 08:15 | |
| `factory-queue` | `~/lab-runs/queue-day31e.sh` (`.stop` beside it): when AquaLine ends UndaVerde `uv18` (`5fb8d66a`, 136 rows, out `~/lab-runs/uv18mx`); when the chain ends, 11:00 at the latest, PressGuard `ps23` (`31162ad4`, 554 rows, 8 pods, out `~/lab-runs/ps23mx`), which replaces `ps22` | |
| `factory-psk` | proof of `ps23`'s commit: level 2 as predicted (reference passes in 571 s, the jump fails `native-suite,run-completes`), level 1 still flying, `~/lab-runs/psk` | |
| `factory-mp16` | MedPanel `mp16` (`c5a4e9a7`, 166 rows, one pod a level, out `~/lab-runs/mp16mx`), to about 08:20 | |
| `ss01` (`w279`) | SlideStage, spec and host model, `~/lab-wt/slidestage-spec`; task `...ff20c21f-1654-4551-978c-3b47f3d402a5` | 09:30 |
| `cl06` (`w281`) | CargoLog build step 3: reference, starters, typed lines, margins, `~/lab-wt/cargolog-scn`, 8 pods; task `...1eb700a5-ea64-4af9-b7b5-849fdbf6e892` | 10:30 |
| `so04` (`w282`) | PartiSafe solved from the statement alone, designs in `~/lab-scratch/so04`, runs `~/lab-runs/so04`; task `...dbf5b071-f3ee-4d84-987f-b79642f216c8` | 10:00 |
| `qk18` (`w284`) | QuakeNet on labkit 1.8.0, level 2's test files in the starter, `~/lab-audit/quakenet`; task `...3e74a668-4526-478f-aa98-2648f974fe58` | 09:30 |
| `vk18` (`w289`) | VanGate on labkit 1.8.0, `~/lab-audit/vangate`; task `...839e8acf-9a80-4a24-a296-cb3ac9f752a5` | 09:45 |
| `sk18` (`w287`) | SkyPatch on labkit 1.8.0, `~/lab-audit/skypatch`; task `...73f710d0-6403-4152-a956-09f48adc95a4` | 09:10 |

That is six FEP streams, the limit. Briefs `~/lab-reports/20261226/briefs/` (next number `w294`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **The labkit 1.8.0 wave.** Common brief `w283-kit180-common.txt`, one file a scenario, ready to dispatch as streams free up, in this order:
   `w288-uk18` (UnderDeck), `w290-yk18k` (YubiKey), `w291-hk18` (HALO), `w292-gk18` (GhostTag), `w293-bk18` (VoltChain). Task
   text as `qk18`'s: read the common file, then the scenario's. The rest (PressGuard, AquaLine, GaraVoce, TideMark, ColdGate, TimeCage, GridSync, PinVault, CarpatSat, QuietTick, StackWatch, TurnKeeper,
   SteadyCut) has no other reason for an image yet; their files are written when they have one. What is not out by 09:00 goes to Sonnet after 11:24.
2. AquaLine `aql27` clean -> margins, INSTRUCTOR and MEASUREMENTS, registry, pack-commands (drop `expected_commit`), old sessions flown again,
   registry and gate rebuilt, **and only then** `touch ~/lab-runs/aql27mx/PROMOTED`, before 09:00. Move `park2.sh`, `unpark.sh` into `factory/bin`.
3. Back from the wave: MedPanel (`mp16` flies; when clean: counts in INSTRUCTOR.md 19 and 35 -> 20 and 36, registry, pack entry, two rounds) and MeterLink (`lk19` flies, 156 rows; when clean: registry, pack entry, two rounds).
4. `uv18` clean -> registry, pack entry, rounds on three levels (owed again: every statement changed). `ps23` the same, on four levels, with its node-log pairs.
5. Read `ss01` (rerun `stage.py --runs`, tests), `cl06`, `so04`; commit and push. PartiSafe next: findings of `so04` into the statement, mutants, then the matrix.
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
