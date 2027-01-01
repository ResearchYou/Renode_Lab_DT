# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 11:32

## Clock

| What | When |
|---|---|
| FEP owner token | valid until **1 Jan 12:17** (`factory/bin/fep-probe.py` prints it); no session starts any more on this one |
| Workers now | DeepSeek on opencode (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "2800 2". Running: UnderDeck `ud20` (level 3 done), UndaVerde `uv21` with its extra seeds `uv21s`. Then TurnKeeper `bn11` (`a6767fe3`, labkit 1.11.0), PressGuard `ps23` (two EXPECTED files, own compare script), GridSync `gs09`, AquaLine `aql29`, PinVault `pv13`, ColdGate `cg18`, TimeCage `tc14`, MeterLink `mt10` | |
| `factory-carry-bms17`, `factory-carry-sp22` | VoltChain's three rounds (35 judged runs) and SkyPatch's (11) flown again on the images of record: only words on how a run ends changed. Reports in `~/lab-runs/carry/go-{bms17,sp22}.log`; what is carried goes into the gate | |
| `rl03`, `sg03`, `helio2`, `uv22`, `tm16` | DeepSeek workers on briefs `w349` (RailLock, after `rl02` `d55459ec`: a plan that shows why a section is held until the next one is occupied), `w344` (StreamGate's judge), `w345` (HelioCharge, second probe with two panels), `w346` (UndaVerde's next image: labkit 1.12.0, late loops, the wishes of 18 sessions), `w348` (TideMark's next image: the power-on sentence that could cost a right firmware its check, labkit 1.12.0, late loops; tree `~/lab-wt/tidemark-marks`) | 12:10, 11:58, 12:00, 12:08, 12:08 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w350`; `w347-bms18.txt` is written and waits for a token), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Review the four workers** (whole diff, tests, own adversarial designs; for the judges also designs that look only every reaction time, in both orders of handling), commit, push, merge. Then RailLock's build step 1, StreamGate's build, HelioCharge's specification if the second probe says GO.
2. **With a new token**: the rounds of `~/lab-sessions/logs/rounds-0101.tsv` (SlideStage `ss10`, TurnKeeper `bn11`, UnderDeck `ud20`; a line starts when its flight is `PROMOTED`), worker `bms18` on `w347` (VoltChain: pace marks, busy limit, late loops, a true budget).
3. **Flights as they end**: `ud20` (pack entry and documents `c7b9c1b8`), `uv21` (margins from 20 seeds; its rounds can be carried from `uv20`, same surface), `bn11`, `ps23`, then the rest. Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn10`, GhostTag `gt28`, UndaVerde `uv20`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`.
5. **Every scenario's next image**: labkit 1.12.0 (tells a loop that begins late; 1.10.0 voids it each time when its cost lies in two slices), one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). The seven images that wait in the queue are on 1.8.0 or 1.10.0 and fly as they are. TimeCage can take it with `awake=0.75`.
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe, GhostTag and TideMark (its first point could cost a right firmware its check). MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- **A new FEP token before 12:17 today**: without it no worker and no round runs; flights, records and reviews go on.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
