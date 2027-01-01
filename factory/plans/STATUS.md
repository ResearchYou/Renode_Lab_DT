# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 17:20

## Clock

| What | When |
|---|---|
| FEP owner token | renewed by the owner, ends **2 Jan 15:40** (`factory/bin/fep-probe.py` prints it; first token after 0.2 s at 17:13) |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one. Without a token: Sonnet 5.6 (`claudeAgent`), two at a time; the two still out end by 20:20 and are not replaced by Sonnet |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "9000 5" while workers and rounds need pods ("3600 2" otherwise). Running: PressGuard `ps23` (two EXPECTED files, own compare script; 156 rows a level, 26 done in four hours, so into 2 January), AquaLine `aql29` (half done, about 20:00), PinVault `pv13b` (level 2 again at 2560 MiB, about 19:00; level 1 is done in `pv13mx`, EXPECTED corrected, uncommitted in `~/lab-wt/pinvault-scn`). Then GridSync `gs10` (`76e7b9e1`), `hold` (62 images with and without the hold to real time; `factory/thesis/tools/hold_pairs.py report ~/lab-runs/hold`), ColdGate `cg18`, TimeCage `tc14`, SteadyCut `mt10`, UndaVerde `uv22` (`80e896cf`), TideMark `tm16` (`ece0b6ec`), `gvr300` (300 draws of one reference) | |
| `factory-rounds` | the seven persona rounds of `~/lab-sessions/logs/rounds-0101.tsv`, two sessions at a time, since 17:14 | no start after 2 Jan 14:30 |
| `factory-rlstudy3` | RailLock's host study with the repaired judge, 2000 seeds a level (`~/lab-runs/rlstudy3`); then `rlfill.py`, commit of `~/lab-wt/raillock-spec`, merge | about 17:35 |
| `factory-heliostudya`, `-b` | HelioCharge's repaired draw, 300 draws a level on three bases (`~/lab-runs/heliostudy`); then the shares and margins of its SPEC (`~/lab-wt/mppt-probe`, `a9ed56d7`), merge | about 19:30 |
| `bms18` | DeepSeek on `w347`: VoltChain's next image, tree `~/lab-audit/bms` | 21:15 |
| `mp17` | DeepSeek on `w357`: MedPanel's next image, tree `~/lab-wt/medpanel-scn` | 21:15 |
| `sg05` | Sonnet on `w355`: StreamGate's host model repaired, every accepted design flown; trees `~/lab-wt/stream-spec` and `~/lab-wt/streamgate-scn` | 20:20 |
| `rl08` | Sonnet on `w360`: RailLock's two images, budget, late rows, IDE; tree `~/lab-wt/raillock-scn` | 20:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w364`; `w358`, `w359`, `w363` go out as memory allows; `w361-rl09` and `w362-rl10` follow the review of `rl08`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Workers**: `lk20` on `w358` (MeterLink), `cs20` on `w359` (CarpatSat), then `fk01` on `w363` (wrong programs at their best constant, no pods), each as soon as 2.3 GB of memory are free on the relay (RailLock's study frees 1.3 GB); six streams at most with the two sessions.
2. **Review `rl08` and `sg05`** when they end (about 20:00): duties counted from the firmware's answer, checks that pass without their situation, looks on one grid with the plan, **wrong designs whose constant was never scanned** (rule 10c). Then side by side `rl09` on `w361` (RailLock's rows as patches, pack, EXPECTED; own tree `~/lab-wt/raillock-rows`, to be cut from the commit of `rl08`) and `rl10` on `w362` (its two statements). After `sg05`: StreamGate's plan writer, validator and host suite.
3. **Flights as they end**: `pv13b` (compare level 1 from `pv13mx`, level 2 from `pv13b`), `aql29`, `ps23`, then the rest. A flight whose matrix holds a loop of resets asks for 2560 MiB a pod. Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt28`, UndaVerde `uv21`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`.
5. **Every scenario's next image**: labkit 1.14.0 (a loop that begins late; a firmware that sleeps and is dear to simulate; a run that outlives its plan; `not_shown` for a check without its situation) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `uv22` and `tm16` have it; the seven before them in the queue are on 1.8.0 to 1.11.0 and fly as they are. A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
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
