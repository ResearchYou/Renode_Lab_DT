# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 23:20

## Clock

| What | When |
|---|---|
| FEP owner token | renewed by the owner, ends **2 Jan 15:40** (`factory/bin/fep-probe.py` prints it; first token after 0.3 s at 22:26) |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one. Without a token: Sonnet 5.6 (`claudeAgent`), two at a time; both of those have ended |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`; reordered 20:33, small ones first: GridSync asks for 8.8 GiB and held seven others back); `.reserve` is "5000 3" ("3600 2" without workers that fly). Running: PressGuard `ps23` (two EXPECTED files, own compare script; until about 14:00 on 2 January), SteadyCut `mt10` (`a27a6d86`). Then RailLock `rl13` (230 rows, its first matrix), MeterLink `lk20` (`bf8a1888`), ColdGate `cg18`, VoltChain `bms18` (`e6933aa7`), CarpatSat `cs20` (`a3aaef52`, statements changed: regression and new rounds), GridSync `gs10` (`76e7b9e1`), UndaVerde `uv22` (`80e896cf`), TimeCage `tc14`, `hold` (62 images with and without the hold to real time; `factory/thesis/tools/hold_pairs.py report ~/lab-runs/hold`) | |
| `factory-rounds` | the persona rounds of `~/lab-sessions/logs/rounds-0101.tsv`, two sessions at a time; done `ss10-l1`, `bn11-l2`, `ud20-l1`, `ud20-l2`, `ss10-l2`, `ud20-l3`, `bn11-l1`, `aql29-l1`; running `aql29-l2`, `mp18-l1`; then `mp18-l2`, `tm16-l1`, `tm16-l2` | no start after 2 Jan 14:30 |
| `hc04` | DeepSeek on `w364`: HelioCharge's plant in C#, two firmwares, twin against host model; tree `~/lab-wt/heliocharge-scn` | 01:30 |
| `fk01` | DeepSeek on `w363`: do the wrong programs of four scenarios fail at their best constant too (a study, no pods, everything under `~/lab-scratch/fk01`) | 01:30 |
| `sg07` | DeepSeek on `w370`: StreamGate's grader (sender in the capture, forged frames end as FAIL, kit 1.15.0), tree `~/lab-wt/streamgate-scn` (`3f269d8c`) | 02:15 |
| `yk22` | DeepSeek on `w374`: YubiKey levels 2 to 4, no pass for a program that remembers no pair; tree `~/lab-wt/yubikey-l3` (`d78b1a58`, `yk21`'s level 2 is in) | 02:45 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w375`; `w366`, `w368`, `w367`, `w372`, `w373` wait for a free stream), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Workers**: all six streams are taken (two sessions, `hc04`, `fk01`, `sg07`, `yk22`). Next, in this order: `vg13` on `w366` (VanGate), `hc26` on `w368` (HALO), `qn26` on `w367` (QuakeNet), `pp01` on `w372` (can other levels be passed by playing the printed plan). A worker that cannot end before 03:00 starts after the engine's restart (04:40). Briefs to write: RailLock's hints, YubiKey on labkit 1.15.0 (after `yk22`), GhostTag, StackWatch, QuietTick. `ud21` on `w373` (UnderDeck: the host check that refuses a right filter, the sample suite; no pod, fits before 03:00).
2. **RailLock**: statements and rows are in (`c5813f78`, 296 tests); after `rl13`: margins, registry, hints, a round, a solution from the statement alone. **StreamGate**: interface, host suites and check table are in (`3f269d8c`); the grader is with `sg07`.
3. **Flights as they end**: `mt10`, `rl13`, `ps23`, then the rest. A matrix with a loop of resets asks for 2560 MiB a pod only where the reset macro loads the ELF or fills the RAM (PinVault, CargoLog, StackWatch). Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm16`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt28`, UndaVerde `uv21`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`, PinVault `pv13`, AquaLine `aql29`, MedPanel `mp18`. YubiKey `yk20` stays of record with a known hole at levels 2, 3 and 4 (a program that remembers no pair passes) until `yk22`'s images have flown.
5. **Every scenario's next image**: labkit 1.14.0 (a loop that begins late; a firmware that sleeps and is dear to simulate; a run that outlives its plan; `not_shown` for a check without its situation) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `tm16`, `uv22`, `bms18`, `lk20` and `cs20` have it; the others in the queue are on 1.8.0 to 1.11.0 and fly as they are. New images take labkit **1.15.0** (base image built; a loop that begins inside a slice, with resets). A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and GhostTag. MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 5 GB of other projects' files in `/tmp` (memory), root disk 98 % full (870 MB free at 23:15; 7.9 GB of it is the package cache, 4 GB the journal, 5.9 GB Docker's build cache).
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
