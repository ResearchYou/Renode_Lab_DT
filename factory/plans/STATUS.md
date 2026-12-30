# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 22:25

## Clock

| What | When |
|---|---|
| FEP engine | **down since about 13:49 on 30 Dec** (health 503, probe 502, again at 19:14); the owner's to restart, we only probe |
| Fallback while it is down | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| FEP owner token expires | 31 Dec 11:24; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| `cl03` | CargoLog's bench, level 2 events and a complete power cut (brief `w269`, 8 pods) | `~/lab-wt/cargolog-scn` (`stm32f4/cargolog`) | 31 Dec 03:30, report 03:10 |
| `au04` | five right designs nobody has flown: SkyPatch, UnderDeck 3, YubiKey 4, VanGate, PressGuard (brief `w268`, 10 pods) | `~/lab-runs/au04` (to be marked `NOT_EVIDENCE`) | 31 Dec 03:45, report 03:25 |

Flights (each has an `orch.log` and, at the end, `compare-l<level>.txt`; `touch STOP` in its directory stops it):

| Flight | What | Commit |
|---|---|---|
| `~/lab-runs/aql26/` | AquaLine `aql26`, 356 rows: mirror check repaired, hints and two more pass rows for level 2 | `61e1e188` |
| `~/lab-runs/qn24l2/`, then `qn24l1` | QuakeNet `qn24`: level 2 first (its statement and draws changed), then level 1; 260 rows, 5 pods, since 21:36; `qn22` is abandoned | `b2261507` |
| `~/lab-runs/vg11mx/` | VanGate `vg11`, 429 rows at 1 pod a level, about 7 h: host-suite repair, `LabSTMCAN.cs`, kit 1.7.1 | `8147c3e8` |
| `~/lab-runs/mp15/go.sh` (then `~/lab-runs/mp15mx/`) | MedPanel `mp15`, 162 rows on 2 pods: an open sentence closed, `so01`'s four designs in the matrix, kit 1.7.1; waits for `aql26` | `6ee17279` |
| `~/lab-runs/lk18/go.sh` (then `~/lab-runs/lk18mx/`) | MeterLink `lk18`, 152 rows: the repetition rule the judge and the statement now share (25 ms), four designs of `so02`, kit 1.7.1; waits for `mp15mx` | `8bc04553` |
| `~/lab-runs/carry/go6.log` | one pod: real sessions' submissions on changed images (90 rows; prediction `PREDICTION-go6.md`) | `carry_round.py` |
| `~/lab-runs/ps22/go2.sh` (then `~/lab-runs/ps22mx/`) | PressGuard `ps22`, 542 rows on four levels, about 12 h; waits for `aql26`, `vg11` and `qn24l2` | `f95c0cdd` |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB). A new flight is one command: `factory/bin/fly-matrix` (builds the commit, flies, compares).

## Next, in this order

1. Take each flight's result: compare clean -> margins, INSTRUCTOR and MEASUREMENTS, registry entry, gate. A clean record needs
   mismatch 0 at every level.
2. Base image `...-kit1.7.1` is built, its self-test passes in a pod (15:19); every scenario takes it with its next image. `REGISTRY.md`
   (Images, column Kit) says who has which.
3. Carried rounds: 176 of 176 judged runs of eight scenarios repeat, all committed, VanGate's 33 on `vg11` with them. "NOT carried" is a
   finding: read the difference. `qn24-l2` is read: 8 of 9 repeat, the ninth fails for the same cause at an earlier check. The pack of `go6` is a regression run (`REGRESSION.json` in it): a pass that fails now is
   explained before the image is of record. Do the same for `ps22` once its images exist.
4. Review `cl03` and `au04`. Briefs for the next free slots, in this order: PartiSafe's references, starters and margins (`w270-pb05`, 8 pods), then memory
   that outlives a power cut (CarpatSat, StackWatch: ROADMAP 30 Dec, no brief yet), then one more scenario solved from its statement alone (`so01` and `so02`
   each found a defect; next CarpatSat 2 or HALO), then the missing pack commands (contract rule 11): HALO, YubiKey, VoltChain, GhostTag, UnderDeck, GaraVoce, MeterLink,
   each before its next image.
5. When FEP is back: probe, at most six streams. Rounds needed because the level never had one or its surface changed: AquaLine 1 and 2 (`aql26`), QuakeNet 2 (`qn24-l2`),
   MedPanel 1 and 2 (`mp15`), CarpatSat 1 and 2 (`cs17`), MeterLink 1 (150 min) and 2 (`lk18`), GridSync 2 (`gs08-l2`), GhostTag 2, UndaVerde 1, 2 and 3 (`uv17`); pass `TOKEN_END`.
6. `vg11` and `ps22` clean -> registry entry, `pack-commands.yaml` entry; `ps22` also needs pairs with node logs and new rounds on four levels
   (the statement changed). Waiting for an image: TurnKeeper's reworded R4 (`498c157f`), HALO `83b7693d`.
7. After every round: `replay_rejected.py` before its numbers are used (five right firmwares had been refused, LEDGER 30 Dec 18:43).
8. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
9. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- FEP is down since 13:49 on 30 Dec; nobody here may restart it.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog; UI details; CPU governor (sudo card); reboot.
