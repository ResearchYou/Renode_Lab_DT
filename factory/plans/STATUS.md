# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 12:20

## Clock

| What | When |
|---|---|
| FEP owner token | **expired 1 Jan 12:17** (`factory/bin/fep-probe.py` prints it); no worker and no session until the owner has minted a new one |
| Workers now | DeepSeek on opencode (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "2800 2". Running: UnderDeck `ud20` (level 3 done), UndaVerde `uv21` with its extra seeds `uv21s`. Then TurnKeeper `bn11` (`a6767fe3`, labkit 1.11.0), PressGuard `ps23` (two EXPECTED files, own compare script), GridSync `gs09`, AquaLine `aql29`, PinVault `pv13`, ColdGate `cg18`, TimeCage `tc14`, MeterLink `mt10`, UndaVerde `uv22` (`80e896cf`), TideMark `tm16` (`ece0b6ec`) | |
| `factory-carry-bms17` | VoltChain's three rounds (35 judged runs) flown again on the image of record: only words on how a run ends changed; level 1 is carried. SkyPatch's (11) is done. `~/lab-runs/carry/go-{bms17,sp22}.log`; what is carried goes into the gate | |
| `factory-sgfull` | StreamGate's judge as reviewed, 1,000 seeds of bases 1 and 50001: `~/lab-runs/sgfull/`; its counts go into SPEC decision 17 and sections 5 and 6 | about 13:05 |
| `factory-rlfull` | RailLock's host study, 1,000 seeds of bases 1 and 50001, on `f939f807`: `~/lab-runs/rlfull/`; its counts replace every number marked `(100 seeds)` in the SPEC and the sentences on 2,000 seeds | about 13:20 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w353`; `w347`, `w350`, `w351`, `w352` are written and wait for a token), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Numbers into the two SPECs** when `~/lab-runs/sgfull/DONE` and `~/lab-runs/rlfull/DONE` exist (StreamGate decision 17, sections 5, 6; RailLock header, sections 4, 6, 8, margins, and `RGNUMBERS`), push, merge.
2. **With a new token**, in this order, never more than six streams, probe before each: the rounds of `~/lab-sessions/logs/rounds-0101.tsv` (two at a time; SlideStage `ss10` can start, TurnKeeper `bn11` and UnderDeck `ud20` when their flights are `PROMOTED`); workers `bms18` on `w347` (VoltChain: pace marks, busy limit, late loops, a true budget), `rl04` on `w350` (RailLock build step 1, tree `~/lab-wt/raillock-scn`; `rl03` is merged), `sg04` on `w351` (StreamGate build step 1, `~/lab-wt/streamgate-scn`), `helio3` on `w352` (HelioCharge's specification and host model, `~/lab-wt/mppt-probe`).
3. **Flights as they end**: `ud20` (pack entry and documents `c7b9c1b8`), `uv21` (margins from 20 seeds; its rounds can be carried from `uv20`, same surface), `bn11`, `ps23`, then the rest. Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn10`, GhostTag `gt28`, UndaVerde `uv20`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`.
5. **Every scenario's next image**: labkit 1.12.0 (tells a loop that begins late; 1.10.0 voids it each time when its cost lies in two slices), one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `uv22` and `tm16` have it; the seven before them in the queue are on 1.8.0 to 1.11.0 and fly as they are. A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and GhostTag. MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- **A new FEP token** (the last one ended 1 Jan 12:17): without it no worker and no round runs; flights, records and reviews go on.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
