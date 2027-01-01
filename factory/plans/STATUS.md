# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 22:12

## Clock

| What | When |
|---|---|
| FEP owner token | renewed by the owner, ends **2 Jan 15:40** (`factory/bin/fep-probe.py` prints it; first token after 0.6 s at 19:15) |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one. Without a token: Sonnet 5.6 (`claudeAgent`), two at a time; both of those have ended |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`; reordered 20:33, small ones first: GridSync asks for 8.8 GiB and held seven others back); `.reserve` is "5000 3" ("3600 2" without workers that fly). Running: PressGuard `ps23` (two EXPECTED files, own compare script; until about 14:00 on 2 January), `gvr300` (300 draws of one reference), TideMark `tm16`; done: MedPanel `mp18` (`8041ff6a`, statement reworded, so its rounds fly again on it: `carry_round.py --reworded`). TideMark `tm16` (`ece0b6ec`). Then SteadyCut `mt10`, MeterLink `lk20` (`bf8a1888`), ColdGate `cg18`, VoltChain `bms18` (`e6933aa7`), CarpatSat `cs20` (`a3aaef52`, statements changed: regression and new rounds), GridSync `gs10` (`76e7b9e1`), UndaVerde `uv22` (`80e896cf`), TimeCage `tc14`, `hold` (62 images with and without the hold to real time; `factory/thesis/tools/hold_pairs.py report ~/lab-runs/hold`) | |
| `factory-rounds` | the persona rounds of `~/lab-sessions/logs/rounds-0101.tsv`, two sessions at a time; done `ss10-l1`, `bn11-l2`, `ud20-l1`, `ud20-l2`, `ss10-l2`; running `ud20-l3`, `bn11-l1`; then `aql29-l1`, `aql29-l2`, `mp18-l1`, `mp18-l2` | no start after 2 Jan 14:30 |
| `rl09` | DeepSeek on `w361`: RailLock's wrong and other right designs in C, pack, EXPECTED, each flown once; tree `~/lab-wt/raillock-rows` | 00:30 |
| `hc04` | DeepSeek on `w364`: HelioCharge's plant in C#, two firmwares, twin against host model; tree `~/lab-wt/heliocharge-scn` | 01:30 |
| `fk01` | DeepSeek on `w363`: do the wrong programs of four scenarios fail at their best constant too (a study, no pods, everything under `~/lab-scratch/fk01`) | 01:30 |
| `sg07` | DeepSeek on `w370`: StreamGate's grader (sender in the capture, forged frames end as FAIL, kit 1.15.0), tree `~/lab-wt/streamgate-scn` (`3f269d8c`) | 02:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w373`; `w371`, `w366`, `w368`, `w367`, `w372` wait for a free stream), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Workers**: all six streams are taken (two sessions, `rl09`, `hc04`, `fk01`, `sg07`). Next, in this order: **`yk21` on `w371`** (YubiKey level 2 can be passed by counting requests: drawn requests, contract rule 10d), `vg13` on `w366` (VanGate), `hc26` on `w368` (HALO), `qn26` on `w367` (QuakeNet), `pp01` on `w372` (can other levels be passed by playing the printed plan). A worker that cannot end before 03:00 starts after the engine's restart (04:40). Briefs to write: YubiKey on labkit 1.15.0 (after `yk21`), GhostTag, StackWatch, QuietTick.
2. **RailLock**: statements in (`fd815421`), rows with `rl09`; then images with both, the matrix, hints, a round. The images `rl08-l1`, `-l2` hold a placeholder statement. **StreamGate**: interface, host suites and check table are in (`3f269d8c`); the grader is with `sg07`.
3. **Flights as they end**: `mp18`, `ps23`, then the rest. A matrix with a loop of resets asks for 2560 MiB a pod only where the reset macro loads the ELF or fills the RAM (PinVault, CargoLog, StackWatch). Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt28`, UndaVerde `uv21`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`, PinVault `pv13`, AquaLine `aql29`, MedPanel `mp18`. YubiKey `yk20` level 2 stays of record with a known hole until `yk21`.
5. **Every scenario's next image**: labkit 1.14.0 (a loop that begins late; a firmware that sleeps and is dear to simulate; a run that outlives its plan; `not_shown` for a check without its situation) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `uv22`, `tm16`, `bms18`, `lk20` and `cs20` have it; the others in the queue are on 1.8.0 to 1.11.0 and fly as they are. New images take labkit **1.15.0** (base image built; a loop that begins inside a slice, with resets). A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and GhostTag. MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
