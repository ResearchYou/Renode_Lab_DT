# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-02 01:12

## Clock

| What | When |
|---|---|
| FEP owner token | renewed by the owner, ends **2 Jan 15:40** (`factory/bin/fep-probe.py` prints it; first token after 1.0 s at 00:58) |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one. Without a token: Sonnet 5.6 (`claudeAgent`), two at a time; both of those have ended |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "5000 3" ("3600 2" without workers that fly). Running: PressGuard `ps23` (two EXPECTED files, own compare script; until about 14:00 on 2 January), MeterLink `lk20` (`bf8a1888`), ColdGate `cg18`. Then VoltChain `bms18` (`e6933aa7`), CarpatSat `cs20` (`a3aaef52`, statements changed: regression and new rounds), GridSync `gs10` (`76e7b9e1`), UndaVerde `uv22` (`80e896cf`), TimeCage `tc14`, `hold` (62 images with and without the hold to processor 0, for chapter results-method) |
| `factory-rounds` | the persona rounds of `~/lab-sessions/logs/rounds-0101.tsv`, two sessions at a time; done up to `tm16-l1`; running `tm16-l2`, `rl13-l1`; then `rl13-l2` | no start after 2 Jan 14:30 |
| `yk22` | DeepSeek on `w374`: YubiKey levels 2 to 4, no pass for a program that remembers no pair; tree `~/lab-wt/yubikey-l3` (`d78b1a58`) | 02:45 |
| `ud21` | DeepSeek on `w373`: UnderDeck's host check that refuses a right filter, its sample suite; no pod; tree `~/lab-wt/underdeck-third` (`2e35b9ea`) | 02:45 |
| `pp01` | DeepSeek on `w372`, step 1 only: a table of all levels, which can be passed by a program that knows the printed plan; no flight. Step 2 is a second session after the restart | 02:45 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w377`; waiting: `w368`, `w375`, `w376`, `w366`, `w367`), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. No `find /` and nothing under `/mnt/cephfs` (it hangs). **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **Workers, from 04:40** (probe first; at most six streams with the two sessions, and 2.1 GB of memory free before each): `hc26` on `w368` (HALO), `hc05` on `w375` (HelioCharge, build step 2, first half), `sg08` on `w376` (StreamGate, build step 3: reference in C, starters, margins, three hostile rows), `vg13` on `w366` (VanGate), `qn26` on `w367` (QuakeNet), `pp01` step 2. Briefs to write: YubiKey on labkit 1.15.0 (after `yk22`), GhostTag, StackWatch, QuietTick.
2. **RailLock** `rl13` is of record (28th scenario, `f93b1b94`), every gate item passes but the round, which runs; open: a solution from the statement alone. **StreamGate**: the grader is in (`064bb3cb`). **HelioCharge**: the twin is in (`6f1b317e`); `timer4` slowed down and a 1 ms quantum bring a run from 99 s to 25 (contract rule 15).
3. **Flights as they end**: `lk20`, `cg18`, `ps23`, then the rest. A matrix with a loop of resets asks for 2560 MiB a pod only where the reset macro loads the ELF or fills the RAM (PinVault, CargoLog, StackWatch). Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TideMark `tm16`, SteadyCut `mt10`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt28`, UndaVerde `uv21`, VoltChain `bms17`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`, PinVault `pv13`, AquaLine `aql29`, MedPanel `mp18`, RailLock `rl13`. YubiKey `yk20` stays of record with a known hole at levels 2, 3 and 4 (a program that remembers no pair passes) until `yk22`'s images have flown.
5. **Every scenario's next image**: labkit 1.14.0 (a loop that begins late; a firmware that sleeps and is dear to simulate; a run that outlives its plan; `not_shown` for a check without its situation) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `tm16`, `uv22`, `bms18`, `lk20` and `cs20` have it; the others in the queue are on 1.8.0 to 1.11.0 and fly as they are. New images take labkit **1.15.0** (base image built; a loop that begins inside a slice, with resets). A late row needs its arithmetic (LEDGER 12:01). TimeCage can take it with `awake=0.75`.
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and GhostTag. MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- A new FEP token before **2 Jan 15:40**.
- The hard disk of `k8s-worker1` (`/dev/sda`, CephFS `osd.1`) has been gone since 29 December 02:17: cable or power first; `/mnt/cephfs` hangs until then, and whatever lay on it alone (`cc-datasets`?) is there or nowhere.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 5 GB of other projects' files in `/tmp` (memory). The root disk is at 70 % since 2 January; Docker (15 GB) could follow to `/home` with all containers stopped.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
