# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 14:55

## Clock

| What | When |
|---|---|
| FEP engine | **down since about 13:49 on 30 Dec** (health 503, probe 502); the owner's to restart, we only probe |
| Fallback while it is down | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| FEP owner token expires | 31 Dec 11:24; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| `au02` | Audit, second half: which checks fail a design the statement allows (HALO, YubiKey, PressGuard, VoltChain, AquaLine, VanGate, GhostTag, SkyPatch, QuakeNet, UnderDeck) (brief `w255`) | `~/lab-scratch/au02/`, report `au02.md` | 17:30 |
| `ps01` | PartiSafe (C14): specification and host model (brief `w257`) | `~/lab-wt/partisafe-spec` | 18:30 |

Flights (each has an `orch.log` and, at the end, `compare-l<level>.txt`; `touch STOP` in its directory stops it):

| Flight | What | Commit |
|---|---|---|
| `~/lab-runs/cs17/` | CarpatSat `cs17`: level 1 done, mismatch 0; level 2 rest flying | `c7206cc6` |
| `~/lab-runs/lk17img/` | MeterLink `lk17`: whole matrix with the new budgets (`lk16` had mismatch 0 at both levels) | `de28df68` |
| `~/lab-runs/mp14/img/` | MedPanel `mp14`: level 1 done, mismatch 0; level 2 rest flying | `4943bb9f` |
| `~/lab-runs/tm13/` | TideMark `tm13`: finding T1 repaired | `2f1a2766` |
| `~/lab-runs/uv17/` | UndaVerde `uv17`: findings U1, U2 repaired | `1f27b292` |
| `~/lab-runs/gs08/` | GridSync `gs08`: finding G1 repaired | `6f5286bc` |
| `~/lab-runs/pv12/` | PinVault `pv12`: findings P1, P2 repaired | `5912e9a8` |
| replay | persona firmwares only a host suite stopped, 16 of 25 packs left | `~/lab-runs/cs16/orch.log` |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB). A new flight is one command: `factory/bin/fly-matrix` (builds the commit, flies, compares).

## Next, in this order

1. Take each flight's result: compare clean -> margins, INSTRUCTOR and MEASUREMENTS, registry entry, gate. A clean record needs
   mismatch 0 at every level.
2. MedPanel: persona hints (`factory/personas/hints/`), surfaces, record, gate, first round when FEP is back.
3. Review `au02`; repair what holds in the source, the same way as T1 to P2 (check, accepted row, test, flight).
4. Review `ps01`; then step 1 of PartiSafe's build (the twin's constants).
5. When FEP is back: probe, at most six streams; rounds on `cs17-l2`, `lk17-l1` (150 min), `mp14-l1`; then the repaired ones that
   have no round yet (TideMark, GaraVoce, ColdGate, TimeCage: gate item (g) is UNKNOWN).
6. The replay report when all packs have flown: read every SUSPECT.
7. TurnKeeper's reworded R4 (`498c157f`) and VanGate's `LabSTMCAN.cs` go into their next images.
8. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
9. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- FEP is down since 13:49 on 30 Dec; nobody here may restart it.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel; UI details; CPU governor (sudo card); reboot.
