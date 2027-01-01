# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 14:45

## Clock

| What | When |
|---|---|
| FEP owner token | **expired 1 Jan 12:17** (`factory/bin/fep-probe.py` prints it); no worker and no session until the owner has minted a new one |
| Workers now | **no token: Sonnet 5.6 (`claudeAgent`), two at a time**. With a token: DeepSeek on opencode (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "3600 2" (two workers with a pod each). Running: PressGuard `ps23` (two EXPECTED files, own compare script; one pod a level, 156 rows at levels 2 to 4, so into 2 January), AquaLine `aql29`, and the rest of GridSync's `gs09`, which is **not to be recorded** (LEDGER 14:38). Then PinVault `pv13`, ColdGate `cg18`, TimeCage `tc14`, MeterLink `mt10`, UndaVerde `uv22` (`80e896cf`), TideMark `tm16` (`ece0b6ec`), GridSync `gs10` (`76e7b9e1`) | |
| `factory-gs10probe` | the new rows of GridSync `gs10`, one pod: `~/lab-runs/gs10/probe-l1`, `-l2`; `gs10` joins the queue when they end as `docs/MEASUREMENTS.md` predicts | about 15:10 |
| `rl06` | Sonnet worker on `w354`: RailLock's grader, tree `~/lab-wt/raillock-scn` | 19:00 |
| `helio3` | Sonnet worker on `w352`: HelioCharge's specification and host model, tree `~/lab-wt/mppt-probe` | 18:30 |
| `factory-rlfull` | RailLock's host study, 2 x 1,000 seeds, a third time: the judge counts everything from the request now and `answer_last` is an accepted design. SPEC and tests in `~/lab-wt/raillock-spec` are changed and **not committed** until `~/lab-runs/rlfull/DONE`; then `python3 ~/lab-scratch/rlfill.py --write`, `python3 ~/lab-scratch/rlfill2.py --write`, `@STUDYMIN` by hand | about 14:45 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w357`; `w347` waits for a token, `w355-sg05` for a free place, `w356-rl07` for `rl06`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **RailLock's numbers into its SPEC** when `~/lab-runs/rlfull/DONE` exists, push `dev/raillock-spec`, merge. Build step 1 and the host suites are done and pushed (`stm32f4/raillock`, `a8a69b26`); `rl06` writes the grader, then `rl07` on `w356` (references, starters, margins). StreamGate's build step 1 is done and pushed (`stm32f7-ethernet/streamgate`, `c18e7bbf`); `sg05` on `w355` repairs its host model (tree `~/lab-wt/stream-spec`, at the hub's head) and flies every accepted design. Review `helio3`; in its judge look for what RailLock's got wrong: a duty counted from the firmware's answer instead of its trusted cause.
2. **With a new token**, in this order, never more than six streams, probe before each: the rounds of `~/lab-sessions/logs/rounds-0101.tsv` (two at a time; all seven can start: SlideStage `ss10`, TurnKeeper `bn11`, UnderDeck `ud20`); workers `bms18` on `w347` (VoltChain: pace marks, busy limit, late loops, a true budget).
3. **Flights as they end**: `aql29`, `ps23`, then the rest. `gs09` only for its level 2 (any other row void?) and for the processor seconds of accepted designs. Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt28`, UndaVerde `uv21`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`.
5. **Every scenario's next image**: labkit 1.13.0 (a loop that begins late; a firmware that sleeps and is dear to simulate) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `uv22` and `tm16` have it; the seven before them in the queue are on 1.8.0 to 1.11.0 and fly as they are. A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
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
