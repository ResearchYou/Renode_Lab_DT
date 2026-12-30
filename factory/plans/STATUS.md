# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 12:45

## Clock

| What | When |
|---|---|
| FEP owner token expires | 31 Dec 11:24 (new one seen 30 Dec 12:28); only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| `mp09` | MedPanel step 4: the two statements (brief `w246`) | `~/lab-wt/medpanel-scn` | 14:45 |
| `lk13` | MeterLink: R14 and R15 into level 1, design and host model (brief `w248`) | `~/lab-wt/meterlink-scn` | 15:15 |
| `mu01` | Probe for C14 PartiSafe: does the twin catch every forbidden memory access (brief `w247`) | `~/lab-wt/spike-mpu` | 15:30 |
| `mp08r` | MedPanel images `mp08r-l1/-l2` (`9af9bb2d`): reference and three never-sleeping variants under the 80 s budget | `~/lab-scratch/mp08r/go.log`, `~/lab-runs/mp08r/` | none |
| replay | 128 host-stopped persona firmwares of 25 images flown past the host suite | `~/lab-runs/cs16/orch.log`, `~/lab-runs/replay-1230/REPORT.md`; stop: `touch ~/lab-runs/cs16/STOP` | none |
| chain m | persona round `cs16-l2` since 12:39 (180 min, three at a time) | `~/lab-sessions/logs/chain-day30m.sh`, `chain.log` | 31 Dec 09:45 |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB): `~/lab-runs/cs16/WORKERS` names the workers whose pods go before the replay.

## Next, in this order

1. `mp08r`: the 80 s budget holds (reference and "wait removed" pass, polling the clock or the inputs fails before half of
   the plan); numbers into `docs/MEASUREMENTS.md`.
2. Review `mp09`; then `mp10` (hints, `docs/SCENARIO.md`, evidence table; brief `w249` is written), images, matrix (step 5).
3. Round `cs16-l2`: feedback, replay of its host-stopped runs, gate (g).
4. The replay report: read the case of every SUSPECT; correct the suites that are wrong.
5. Review `lk13`; then `lk14`: reference, starters, statements, images, matrix, round (wishes in `ROADMAP.md`, 30 Dec 12:45).
6. Review `mu01`; on GO the spec of PartiSafe, on NO-GO the spec of RailLock (C11).
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel; UI details; CPU governor (sudo card); reboot.
