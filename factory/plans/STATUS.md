# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 07:18

## Clock

| What | When |
|---|---|
| FEP owner token | valid until **1 Jan 12:17** (`factory/bin/fep-probe.py` prints it); rounds stop starting sessions at 11:15 |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "2800 2" (memory, CPU) beside what the workers hold already. Running: VoltChain `bms17` (`fd08f3f5`, 432 rows, 6 pods, rest rows since 04:30, until about 10:30). Then SkyPatch `sp22` (`b05434df`, 85 rows) and its 23 winters for the margins `sp22ref`, PressGuard `ps23` (`31162ad4`, one pod a level; compare like GhostTag, two EXPECTED files), GridSync `gs09` (`afcb7793`), AquaLine `aql29` (`306d0fda`), PinVault `pv13`, ColdGate `cg18`, TimeCage `tc14`, SteadyCut `mt10`. | |
| `carry-gt28`, `carry-uv20` | firmwares of the last rounds on the new images, one pod each, regression only | |
| `rl01`, `ss10`, `ud20`, `sg01` | DeepSeek workers on briefs `w334` (RailLock, specification and host model), `w337` (SlideStage's check `idle`, labkit 1.10.0), `w330` (UnderDeck level 2, third flight, labkit 1.10.0), `w338` (feasibility probe for StreamGate, a TCP server with a slow client) | 10:30, 11:30, 11:45, 11:45 |
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231b.tsv`. Done since midnight, every session passed: CargoLog `cl10`, SlideStage `ss09`, PartiSafe `pt05`, TideMark `tm15` level 2. Running or next: TurnKeeper `bn10` level 1, GhostTag `gt28` (3), UndaVerde `uv20` (3). To add: SlideStage `ss10` (2), SkyPatch `sp22`. Two sessions at most (`sessions.max`), none with less than 1,700 MiB available (`mem.min`); log `chain.log`. | 1 Jan 11:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w339`; `w331`, UnderDeck's statement and rows for the third flight, is written after `w330` is done), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Next briefs**: `w331` (statement, hints and rows of UnderDeck's third flight) when `ud20` is accepted, not written yet; RailLock's build step 1 after `rl01`. `ud19` (UnderDeck on labkit 1.9.0) is accepted (`7df9c7e9`).
   **labkit 1.10.0** is merged (`97b61cd5`) and has its base image (`kit1.10.0`, `sha256:5a27455c75b2`): a firmware that was awake for more than half of the time or looped late has failed when the budget stops it, and a red build shows its first error whole. New images take it, none is built for it alone.
2. **Flights as they end**: `bms17`, `sp22` (margins from 25 winters; then the sentence of its INSTRUCTOR about the 25 winters of `sp21`), `ps23` (compare with its own script: two EXPECTED files), then the rest of the list.
   Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
3. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn10`, GhostTag `gt28`, UndaVerde `uv20`. The gate has one open item, (g), for GhostTag and UndaVerde until their rounds are done; TurnKeeper's level 1 round runs.
   SlideStage gets its check `idle` (`ss10`): after it the hints files `slidestage-ss10-l1/l2.md`, when a board pin changes (`renode/README.md`), the matrix, new rounds.
4. **Rounds**: they run by themselves, see `factory-rounds`. Add lines to `rounds-1231b.tsv` while the queue runs.
5. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and TideMark (its first point could cost a right firmware its check). Elsewhere: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid), YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
