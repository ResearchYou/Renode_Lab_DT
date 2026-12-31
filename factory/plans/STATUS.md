# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 05:47

## Clock

| What | When |
|---|---|
| FEP engine | healthy (first token 0.5 s with six streams at 05:42) |
| FEP owner token expires | **31 Dec 11:24**; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| After the token | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units now: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-chain-f`, `factory-chain-g` | QuakeNet 2 (`qn24-l2`, six personas, two at a time), MeterLink 1 (`lk18-l1`), then AquaLine 2 (`aql27-l2`) once `~/lab-runs/aql27mx/PROMOTED` exists. Log `~/lab-sessions/logs/chain.log`; `chain.stop` ends them | last launch 09:45 |
| (paused) | the launcher of `lk18-l1` is stopped with SIGSTOP so that two workers fit under six streams; one persona left. The pid and `kill -CONT` are in `chain.log` | resume when `pb07` or QuakeNet's round is done |
| `factory-aql27` | AquaLine `aql27` (`e9c63996`), the last 243 rows of both levels on 8 pods since 05:27, to about 07:30; result `~/lab-runs/aql27mx/compare-l<n>.txt` | |
| `factory-queue` | `~/lab-runs/queue-day31b.sh`: when AquaLine ends UndaVerde `uv18` (`f2b7ac3e`, 130 rows); when the chain ends, 11:00 at the latest, PressGuard `ps22` (467 rows left of 542, 12 pods) and its eight rows in `~/lab-runs/ps22s` | |
| `factory-carry-qn24l1` | QuakeNet 1: the nine judged runs of `qn21`'s round again on `qn24-l1`; the participant sees the same bytes, so the round may carry over | |
| `ss01` (`w279`) | SlideStage, spec and host model, `~/lab-wt/slidestage-spec`; task `...ff20c21f-1654-4551-978c-3b47f3d402a5` | 09:30 |
| `pb07` (`w275`) | PartiSafe's two statements, `~/lab-wt/partisafe-scn`, no pods; task `...60baf7cb-67bf-44da-b147-f07902902458` | 07:45 |
| `kt02` (`w280`) | labkit 1.8.0: a bad jump fails at once instead of a void run after 15 minutes, `~/lab-wt/kit-abort`, 3 pods; task `...95dab43a-9e44-4b75-8310-fbc2a7a9c2cc` | 08:30 |
| `cl06` (`w281`) | CargoLog build step 3: reference, starters, typed lines, margins, `~/lab-wt/cargolog-scn`, 8 pods; task `...1eb700a5-ea64-4af9-b7b5-849fdbf6e892` | 10:30 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w282`), reports `~/lab-reports/20261226/<id>.md`. Relay memory: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search over a transcript or any file above
50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four persona runs and one worker pod fill it.

## Next, in this order

1. As streams free up: `w277-pk-five`, `w276-pk-halo`, `w278-pk-gara` (pack commands and entries, no pods). What is not out by 09:00 goes to Sonnet after 11:24.
2. AquaLine `aql27` clean -> margins, INSTRUCTOR and MEASUREMENTS, registry, pack-commands (drop `expected_commit`), old sessions flown again,
   registry and gate rebuilt, **and only then** `touch ~/lab-runs/aql27mx/PROMOTED`, before 09:00.
3. The gate's open items are all (g), one persona round each: QuakeNet 2 and MeterLink 1 run, AquaLine 2 waits for `aql27`. GhostTag's was a fault of the gate, repaired.
4. `uv18` clean -> registry, pack entry, rounds on three levels (owed again: every statement changed). `ps22` the same, on four levels, with its node-log pairs.
5. Read `ss01` (rerun `stage.py --runs`, tests) and `pb07`; commit and push both branches. PartiSafe next: image and `scenario.yaml`, a solver from the statement alone, then the matrix.
6. Waiting for an image: VanGate `298f1a7d`, TurnKeeper `498c157f`, HALO `83b7693d`, SkyPatch `ec931fc5`, UnderDeck `05baf5e4`, YubiKey `07eff418`, MedPanel and MeterLink (texts, ROADMAP
   31 Dec 05:42). All take labkit 1.8.0 when it exists, so none is built before `kt02` is read.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used.
9. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ends today at 11:24; after that no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
