# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-02 13:55. **The FEP engine is down since its restart at 04:00** (503 at 13:14; the token is new since 12:29): two Sonnet 5.6 workers at a time until it is back (the owner's rule of 25 December). `~/lab-scratch/fepwait.sh` wakes the orchestrator when it answers; then the flags `ROUND` (`lk20mx`, `yk24mx`, `cs20mx`, `gt29mx`) and the next DeepSeek workers.

## Clock

| What | When |
|---|---|
| FEP owner token | renewed by the owner on 2 Jan at 12:29, ends **3 Jan 12:29** (`factory/bin/fep-probe.py` prints it) |
| Workers now | Sonnet 5.6 (`claudeAgent`, `claude-sonnet-5-6`), two at a time, while the engine is down; with it, DeepSeek on opencode (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`); `.reserve` is "3600 2" (two workers with a pod each). Back since 11:30: GridSync `gs10` and TimeCage `tc14` (of record), PressGuard `ps23`, UndaVerde `uv22` (both mismatch 0, to be recorded). Running: `uv22s` (UndaVerde's 18 further reference seeds a level, until about 14:30), `hold` (62 images with and without the hold to processor 0, for chapter results-method) |
| `factory-ps23p` | PressGuard `ps23`: its matrix is back (levels 1 to 4, 558 rows, mismatch 0); now two equal references a level with their trusted logs, two more seeds at level 2 for the margins, one pod (`~/lab-runs/ps23p/go.sh`). Then record it (documents drafted in the tree: `MEASUREMENTS.md`, `NEXT-TAG.md`); its statement changed, so it needs rounds at four levels | 14:45 |
| `factory-carry-tc14` | TimeCage's three rounds, 30 judged runs, flown again on `tc14`, one pod (`~/lab-runs/carry/go-tc14.log`); then `reggate` | about 14:45 |
| `factory-rounds` | the persona rounds of `~/lab-sessions/logs/rounds-0101.tsv`, two sessions at a time; done up to `rl13-l2`. Waiting for their flag `~/lab-runs/<flight>/ROUND`, made once the engine answers: `lk20-l2` (MeterLink), `yk24-l2/-l3/-l4` (YubiKey), `cs20-l1/-l2` (CarpatSat); `gt29-l1/-l2/-l3` (GhostTag, `gt29mx`) | no start after 3 Jan 11:20 |
| `aql30` | Sonnet on `w389`: AquaLine level 2, bus faults at drawn moments; tree `~/lab-wt/aqualine-sched` (`ce3518e3`) | 15:15 |
| `mt11` | Sonnet on `w390`: SteadyCut's next image, a jam nobody can count down to; tree `~/lab-wt/steadycut-scn` (`5966453c`) | 15:45 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w398`; waiting, in this order: `w394` (StreamGate `sg09`: images, budget, late rows), `w387` (HALO `hc27`, head `5dc84a0a`), `w391` (CarpatSat `cs21`, head `0d06da25`), `w395` (UnderDeck `ud24`: a hover throttle no constant can guess), `w396` (GridSync `gs11`: no fault by the clock, kit 1.17.0; head `f9112ad2`, 102 tests), `w397` (labkit 1.18.0: a timed action without stopping the clock, a loop from the second slice on; fresh checkout of the hub), `w388` (HelioCharge `hq07`, head `8203195a`; then `w393`, its references in C), `w392` (`pp04`: the printed plan, every other level), `w383` (what a simulated second costs, a planned experiment), `w366`, `w367`, `w380` (StackWatch), `w381` (QuietTick)), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.1 GB available. Two test suites at most (`pt-wait.sh`), no builds here. No `find /` and nothing under `/mnt/cephfs` (it hangs). **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB).

## Next, in this order

1. **DeepSeek workers as soon as the engine answers** (probe first; at most six streams with the two sessions, and 2.1 GB of memory free before each): in the order of the briefs above. Brief to write: YubiKey on labkit 1.15.0 (low priority: bare metal, its budget rule stops such runs already).
2. **RailLock** `rl13` is of record (28th scenario, `f93b1b94`), every gate item passes, rounds included (6 of 6 and 6 of 6; level 1 four, level 2 three at the first judged run); open: a solution from the statement alone. **StreamGate**: references and starters are in (160 tests); next images (`w394`). **HelioCharge**: twin at 23 processor seconds a run, host suites and check table are in (`a9de4c42`); the grader is in (`8203195a`): two flights an evaluation, 63 s with the build, no hostile program ends void. Next `hq07`, then the reference in C and one alternative a level (build step 3). **HALO**: `hc26` is in (`5dc84a0a`, budget 290 s, ten slices) but not flown: three cheats pass every check, two of them because the corrections are the same in every run; `hc27` draws them, then one image and one matrix for both.
3. **Record next**: PressGuard `ps23` (documents and margins are in the tree, waits for the pairs of levels 1, 3 and 4) and UndaVerde `uv22` (documents in the tree, `tests/margins.py` over `uv22mx` and `uv22s`); both statements changed, so both need new rounds (4 and 3). The flight list is empty after `hold`. A matrix with a loop of resets asks for 2560 MiB a pod only where the reset macro loads the ELF or fills the RAM (PinVault, CargoLog, StackWatch). Record steps: compare, margins, documents, `record-image`, `pack-check`, surfaces, `PROMOTED`, carry or round lines, gate, `ide-check`.
4. Of record since 1 January: TimeCage `tc14`, GridSync `gs10`, TideMark `tm16`, SteadyCut `mt10`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn11`, GhostTag `gt29`, UndaVerde `uv21`, VoltChain `bms18`, SkyPatch `sp22`, SlideStage `ss10`, UnderDeck `ud20`, PinVault `pv13`, AquaLine `aql29`, MedPanel `mp18`, RailLock `rl13`, MeterLink `lk20`, ColdGate `cg18`, CarpatSat `cs20`. YubiKey `yk24` (levels 2 to 4; the printed tables no longer answer for a program without memory), its rounds are still to come.
5. **Every scenario's next image**: labkit **1.17.0** (base image built; a loop or a chain of resets from the third slice on is the firmware's; a failed build names up to five errors, `results.build_errors()`; a loop that begins late; a firmware that sleeps and is dear to simulate; a run that outlives its plan; `not_shown` for a check without its situation) with the contract's sentence on the budget, one line that says what a reset does, rows `loop_late` and `reset_loop_late` begun inside a slice (contract, twin). `tm16`, `uv22`, `bms18`, `lk20`, `cs20` and `gs10` have most of it. UnderDeck's tree is on 1.15.0 and moves with `ud23`. A late row needs its arithmetic (LEDGER 12:01). TimeCage takes it with `awake=0.75` (its `NEXT-TAG.md`).
6. Sentences for the next images, in `docs/NEXT-TAG.md` of CargoLog, GaraVoce, PartiSafe and GhostTag. MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch, YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. After every round: `replay_rejected.py` (the chain runs it), `factory/personas/near_miss.py --only`, and the uncoded stuck points (`mine_feedback.py --uncoded`). Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP engine: 503 since its restart at 04:00 on 2 January. The next token before **3 Jan 12:29**.
- The hard disk of `k8s-worker1` (`/dev/sda`, CephFS `osd.1`) has been gone since 29 December 02:17: cable or power first; `/mnt/cephfs` hangs until then, and whatever lay on it alone (`cc-datasets`?) is there or nowhere.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 5 GB of other projects' files in `/tmp` (memory; its quota stopped a calculation at 12:08, so scratch goes to `~/lab-scratch`). The root disk is at 70 % since 2 January; Docker (15 GB) could follow to `/home` with all containers stopped.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage, RailLock, StreamGate, HelioCharge; UI details; CPU governor (sudo card); reboot.
