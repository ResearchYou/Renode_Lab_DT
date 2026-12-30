# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 17:29

## Clock

| What | When |
|---|---|
| FEP engine | **down since about 13:49 on 30 Dec** (health 503, probe 502, again at 17:28); the owner's to restart, we only probe |
| Fallback while it is down | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; no persona rounds |
| FEP owner token expires | 31 Dec 11:24; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| `cl01` | CargoLog (candidate C9), specification and host model: a recorder on raw flash with bad sectors, error correction, collection and power cuts (brief `w261`) | `~/lab-wt/cargolog-spec` (`dev/cargolog-spec`) | 19:50 |
| `pb02` | PartiSafe, second half of build step 1: level 2 on the twin, restarts, aborts, stack overflow, cost of the watchpoints under load (brief `w262`) | `~/lab-wt/partisafe-scn` (`stm32f4/partisafe`) | 21:30 |

Flights (each has an `orch.log` and, at the end, `compare-l<level>.txt`; `touch STOP` in its directory stops it):

| Flight | What | Commit |
|---|---|---|
| `~/lab-runs/uv17/` | UndaVerde `uv17`: findings U1, U2 repaired | `1f27b292` |
| `~/lab-runs/aql26/` | AquaLine `aql26`, 356 rows: mirror check repaired, hints and two more pass rows for level 2 | `61e1e188` |
| `~/lab-runs/pv12/` | PinVault `pv12`: findings P1, P2 repaired | `5912e9a8` |
| `~/lab-runs/qn22/go.sh` | QuakeNet `qn22` (254 rows): starts by itself when `uv17` and `pv12` have ended; writes `qn22l2`, then `qn22l1` | `7fcb08b4` |
| replay | persona firmwares only a host suite stopped, 16 of 25 packs left | `~/lab-runs/cs16/orch.log` |
| `~/lab-runs/carry/` | persona rounds carried to newer images (`go.log`, then `go2.log`, `go3.log`): ColdGate done; GaraVoce, TimeCage, TideMark, GridSync 1, YubiKey 2 and 4 | `carry_round.py` |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB). A new flight is one command: `factory/bin/fly-matrix` (builds the commit, flies, compares).

## Next, in this order

1. Take each flight's result: compare clean -> margins, INSTRUCTOR and MEASUREMENTS, registry entry, gate. A clean record needs
   mismatch 0 at every level.
2. Base image `...-kit1.7.1` is built, its self-test passes in a pod (15:19); every scenario takes it with its next image. `REGISTRY.md`
   (Images, column Kit) says who has which.
3. Carried rounds: commit each `carried-<image>.json`, then registry and GATE.md (item (g) is judged per level since 17:06, so levels
   without a round now read UNKNOWN). "NOT carried" is a finding: read the difference.
4. Review `pb02` and `cl01`. After these the free slots: one solution a level written from the statement alone (briefs ready: MedPanel `w263-so01`,
   MeterLink `w264-so02`; the surface `meterlink-lk17-l2` must be extracted first, `~/lab-scratch/extract-lk17l2.log`), and
   the missing pack commands (contract rule 11): PressGuard, HALO, YubiKey, VoltChain, GhostTag, UnderDeck, GaraVoce, each before its next image.
5. When FEP is back: probe, at most six streams. Rounds needed because the level never had one or its surface changed: AquaLine 2 (`aql26-l2`),
   MedPanel 1 and 2 (`mp14`), CarpatSat 1 and 2 (`cs17`), MeterLink 1 (150 min) and 2 (`lk17`), GridSync 2 (`gs08-l2`), GhostTag 2; pass `TOKEN_END`.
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
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog; UI details; CPU governor (sudo card); reboot.
