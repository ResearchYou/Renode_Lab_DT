# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 10:50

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
| `lk11` | MeterLink step 5, level 2: patches, EXPECTED, 60-row matrix on `lk08-l2` (brief `w242`) | `~/lab-wt/meterlink-scn` | 13:00 |
| `mp07` | MedPanel step 3: reference of both levels, level 2 starter, 40 seeds a level (brief `w243`) | `~/lab-wt/medpanel-scn` | 13:10 |
| `pv11` | PinVault: both images from `58aae2f4`, whole matrix, two level 2 pairs | `~/lab-runs/pv11/orch-run.log`; stop with `touch STOP2` | none |
| `cs15-replay-a` | CarpatSat: 18 rejected persona firmwares flown past the host suite | `~/lab-runs/cs15-replay/a` | none |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Two workers at a time while the
relay has under 4 GB of memory available (2.6 GB now); the second one must be a cluster-only task.

## Next, in this order

1. `pv11` complete: margins, docs, record in `registry-sources.yaml`, gate, hints `pinvault-pv11-l2.md`, the level 2
   persona round (180 minutes, two sessions at a time) if it can start before 13:00, else with the next token.
2. CarpatSat: if the rejected planners pass every run check, the host case
   `planner-on-at-140-with-20-s-to-eclipse` is a false failure and needs a new image.
3. Review `lk11`; then MeterLink margins, INSTRUCTOR sections, gate, first persona round.
4. Review `mp07`; then MedPanel step 4 (images, statements, budgets; the never-sleeping firmware needs 177 s of
   wall time and 3.1 GB).
5. PinVault budgets for both levels (300 persona minutes against 44 and 111 used), HALO (180 against 40), YubiKey
   level 3 (150 against 38).
6. Gate: `carried_from` for a level whose content did not change with the image (needed by `pv11-l1`).
7. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- **A new FEP token** (the present one expires at 14:44 today).
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, 5.6 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel; UI details; CPU governor (sudo card); reboot.
