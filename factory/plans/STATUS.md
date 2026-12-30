# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 11:45

## Clock

| What | When |
|---|---|
| FEP owner token expires | 30 Dec 14:44; only the owner can mint a new one |
| Last persona launch (`TOKEN_GUARD`) | 30 Dec 13:00 |
| Last worker dispatch | about 12:00; a worker's limit is at most 14:15 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| `lk12` images | MeterLink from `ba176278`, both levels, then the whole matrix (48 and 70 rows) | `~/lab-runs/lk12img/orch.log`; stop: `touch STOP` there | none |
| `mp08` | MedPanel step 4, first half: host suite against other correct designs, the two images, budgets, starters' rows (brief `w245`) | `~/lab-wt/medpanel-scn` | 14:00 |
| `pv11` | PinVault: both images from `58aae2f4`, whole matrix | `~/lab-runs/pv11/orch-run.log`; stop: `touch STOP2` | none |
| `cs16` | CarpatSat: both images from `a86e039c`, matrix, then 128 host-stopped persona firmwares of 25 images flown past the host suite | `~/lab-runs/cs16/orch.log`, `~/lab-runs/replay-1230/REPORT.md`; stop: `touch ~/lab-runs/cs16/STOP` | none |
| chain j | persona rounds `pv11-l2`, then `cs16-l2`; each starts when `~/lab-runs/pv11/PROMOTED` or `~/lab-runs/cs16/PROMOTED` exists | `~/lab-sessions/logs/chain-day30j.sh`, `chain.log` | no launch after 13:00 |
| chain k | MeterLink's first persona round, level 1 on `lk12-l1`, two at a time beside chain j; starts when `~/lab-runs/lk12img/PROMOTED` exists | `~/lab-sessions/logs/chain-day30k.sh` | no launch after 13:00 |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Two workers at a time while the
relay has under 4 GB of memory available (2.6 GB now); the second one must be a light task (no builds here, one pytest at a time). The cluster's
limit is the namespace's memory (22 GiB): `~/lab-runs/cs16/WORKERS` names the workers whose pods go first.

## Next, in this order

1. `pv11` compared without mismatch: commit `docs/margins.json` (computed, not committed) with the matrix numbers,
   record in `registry-sources.yaml`, `registry`, `gate pinvault`, `touch ~/lab-runs/pv11/PROMOTED`.
2. `cs16` compared: margins, record, gate, `touch ~/lab-runs/cs16/PROMOTED`.
3. The replay report: read the case of every SUSPECT; correct the suites that are wrong.
4. `lk12img` compared: matrix numbers and margins (run `tests/margins.py` on `l1-first`, `l2-first`; image names in
   `tests/test_margins.py`) committed, record in `registry-sources.yaml`, gate, `touch ~/lab-runs/lk12img/PROMOTED`.
5. Review `mp08`; then MedPanel's statements, hints and `docs/SCENARIO.md` (model: `w237`), then its matrix (step 5).
   `mp07` is reviewed and pushed (`a5f7115f`).
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120; they ran with 300, 180 and 150).
7. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- **A new FEP token** (the present one expires at 14:44 today).
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, 5.6 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel; UI details; CPU governor (sudo card); reboot.
