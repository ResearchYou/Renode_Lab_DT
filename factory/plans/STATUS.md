# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-30 13:50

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
| `mu01` | Probe for C14 PartiSafe: does the twin catch every forbidden memory access (brief `w247`) | `~/lab-wt/spike-mpu` | 15:30 |
| `mp12` | MedPanel level 1: calibration and matrix on `mp12-l1` (brief `w250`) | `~/lab-wt/medpanel-scn` | 16:30 |
| `mp13` | MedPanel level 2: the same on `mp12-l2` (brief `w251`); its `EXPECTED.l2` is merged by the reviewer | `~/lab-wt/medpanel-scn` | 17:15 |
| `lk14` | MeterLink C side of the new level 1 (brief `w252`) | `~/lab-wt/meterlink-scn` | 15:45 |
| `cs17b` | CarpatSat: the CAN reset fix, reference at 40 random seeds, level 2 | `~/lab-scratch/cs17a/go.log`, `~/lab-runs/cs17b/b/` | none |
| cs17 native | R14's new rule: 24 planners and wrong firmwares at 120 draws | `~/lab-scratch/cs17a/native/n120.log` | none |
| replay | 128 host-stopped persona firmwares of 25 images flown past the host suite | `~/lab-runs/cs16/orch.log`, `~/lab-runs/replay-1230/REPORT.md`; stop: `touch ~/lab-runs/cs16/STOP` | none |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB): `~/lab-runs/cs16/WORKERS` names the workers whose pods go before the replay.

## Next, in this order

1. CarpatSat `cs17`: read `cs17b/b` (all 40 must pass) and `n120.log`; EXPECTED of the two planner mutants and the two new accepted
   designs; commit, images `cs17-l1/-l2`, both matrices with a row at seed 873731267, record, gate.
2. `lk15` (statements, hints) is read and accepted, not committed: it shares the tree with `lk14`. After `lk14`: images `lk16`,
   processor seconds of the never-sleeping rows, fill `@@CPU1@@`/`@@CPU1POLL@@`, starter numbers, matrix, round on level 1 (150 min).
3. Review `mp12`, `mp13`; persona hints and surfaces of MedPanel, record, gate, first round.
4. The replay report: read the case of every SUSPECT; correct the suites that are wrong.
5. Review `mu01`; on GO the spec of PartiSafe, on NO-GO the spec of RailLock (C11).
6. Audit: which of our C# models lower their interrupt lines and empty their queues in `Reset()` (contract, new line); which
   scenarios promise a range whose ends no `pass` row flies (rule 10, new). VanGate's `LabSTMCAN.cs` gets the fix at its next image.
7. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
8. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel; UI details; CPU governor (sudo card); reboot.
