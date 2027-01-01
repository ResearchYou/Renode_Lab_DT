# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 09:48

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
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "2800 2" (memory, CPU) beside what the workers hold already. Running: VoltChain `bms17` (`fd08f3f5`, 432 rows, until about 11:15) and SkyPatch `sp22` (`b05434df`) with its 23 winters `sp22ref` (about 10:20). Then SlideStage `ss10` (`3b146a35`), UnderDeck `ud20` (`d65894be`, rest of the record in `c7b9c1b8`), PressGuard `ps23` (two EXPECTED files, own compare script), GridSync `gs09` (`ded89214`), AquaLine `aql29` (`0fa687ce`), PinVault `pv13` (`495c78b6`), ColdGate `cg18` (`b9848a6b`), TimeCage `tc14`, SteadyCut `mt10` (`a27a6d86`). | |
| `rl02`, `helio1`, `sg02`, `bn11` | DeepSeek workers on briefs `w341` (RailLock: the host model again, judged only by what the yard can see), `w339` (feasibility probe HelioCharge: a solar charge controller, ADC, judged by energy), `w340` (StreamGate, specification and host model), `w343` (TurnKeeper's next image: the search rule, NEXT-TAG, labkit 1.10.0) | 12:00, 11:50, 12:00, 11:55 |
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231b.tsv`. Done since midnight, every session passed: CargoLog `cl10`, SlideStage `ss09`, PartiSafe `pt05`, TideMark `tm15` level 2, TurnKeeper `bn10` level 1, GhostTag `gt28` (3). Running: UndaVerde `uv20` level 2, then 1 and 3. To add when recorded: SlideStage `ss10` (2), UnderDeck `ud20` (3, level 2 with 120 minutes), SkyPatch `sp22` (1, 300 minutes). Two sessions at most (`sessions.max`), none with less than 1,700 MiB available (`mem.min`); log `chain.log`. | 1 Jan 11:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w344`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Next briefs**: RailLock's build step 1 after `rl02`; HelioCharge's specification if its probe says GO; StreamGate's build after `sg02`.
   UnderDeck's third flight is accepted (`d65894be`). **labkit 1.10.0** is in every image that waits except TimeCage's (its reference is awake 54 % of the time) and PressGuard's (1.8.0).
2. **Flights as they end**: `bms17`, `sp22` (margins from 25 winters; then the sentence of its INSTRUCTOR about the 25 winters of `sp21`), `ss10` (then `docs/margins.json` anew and the strict test in `tests/test_margins.py`), `ud20`, `ps23` (compare with its own script: two EXPECTED files), then the rest of the list.
   Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
3. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn10`, GhostTag `gt28`, UndaVerde `uv20`. The gate has one open item, (g), for UndaVerde until its rounds are done.
4. **Rounds**: they run by themselves, see `factory-rounds`. Add lines to `rounds-1231b.tsv` while the queue runs.
5. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe, TurnKeeper, GhostTag and TideMark (its first point could cost a right firmware its check). Elsewhere: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid), YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
   What is still open in every level's latest round, by cause: `../results/feedback/FEEDBACK-TABLES.md`. New sessions show up there as uncoded: read them (codebook beside it) before the table is quoted.
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
