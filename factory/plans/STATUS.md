# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 02:24

## Clock

| What | When |
|---|---|
| FEP engine | **back since 00:45 on 31 Dec** (first token 0.5 s with five streams); down 30 Dec 13:49 to then |
| Fallback while it is down | Sonnet 5.6 delegates (`claudeAgent`, `claude-sonnet-5-6`), two at a time, same briefs; none new while FEP answers |
| FEP owner token expires | 31 Dec 11:24; only the owner can mint one |
| Last persona launch (`TOKEN_GUARD`) | 31 Dec 09:45 |
| Last FEP worker dispatch | 31 Dec about 09:00; a worker's limit is at most 10:50 |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

| Id | What | Where | Limit |
|---|---|---|---|
| (`pb06`) | ended 02:22, partial; its last two pods (PartiSafe level 2: reference, never-sleeping rows, 20 starters) fly on, then I commit its work with kit 1.7.2 | `~/lab-runs/pb06/c-l2-*`, `~/lab-wt/partisafe-scn` | 02:45 |
| `DAY31A` | persona rounds; `aql26-l1`, `cs17-l1`, `cs17-l2` done, now `uv17-l3` (last of this chain), two sessions at a time | `~/lab-sessions/logs/chain-day31a.sh`, `chain.log` | no launch after 02:50 or before 05:00 |
| `DAY31B` | persona rounds; `gs08-l2`, `uv17-l1` done, now `uv17-l2`, two sessions at a time | `chain-day31b.sh` | the same |
| `DAY31C` | after B: `mp15-l1`, `mp15-l2` (MedPanel's first rounds), then `qn24-l2` once `~/lab-runs/qn24l2/PROMOTED` exists | `chain-day31c.sh` | the same |
| `au04` | five right designs nobody has flown: SkyPatch, UnderDeck 3, YubiKey 4, VanGate, PressGuard (brief `w268`, 10 pods) | `~/lab-runs/au04` (marked `NOT_EVIDENCE`) | 31 Dec 03:45, report 03:25 |

Flights (each has an `orch.log` and, at the end, `compare-l<level>.txt`; `touch STOP` in its directory stops it):

| Flight | What | Commit |
|---|---|---|
| `~/lab-runs/qn24l1/` | QuakeNet `qn24` level 1, last 132 rows at 5 pods since 02:08, to about 06:00; level 2 is clean (mismatch 0 over its three directories, margins in `~/lab-scratch/qn24-l2-margins.json`). Then docs, registry, pack command, `touch ~/lab-runs/qn24l2/PROMOTED` | `b2261507` |
| `~/lab-runs/ps22mx/` | PressGuard `ps22`, 542 rows on four levels since 02:16, about 12 h | `f95c0cdd` |
| `~/lab-runs/so03v/` | two designs of `so03` with full logs on `aql26-l2`: how far beside 50 ms the refused pause was stamped (under 0.5 ms, by the report) | - |
| `~/lab-scratch/lk18-carry.log` | surfaces of `lk18`, then eight old submissions of MeterLink 2 on `lk18-l2` (regression) | - |

Briefs `~/lab-reports/20261226/briefs/`, reports `~/lab-reports/20261226/<id>.md`. Memory of the relay: a persona session costs
0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. The cluster's limit is the
namespace's memory (22 GiB). A new flight is one command: `factory/bin/fly-matrix` (builds the commit, flies, compares).

## Next, in this order

1. Take each flight's result: compare clean -> margins, INSTRUCTOR and MEASUREMENTS, registry entry, gate. A clean record needs
   mismatch 0 at every level.
2. Base image `...-kit1.7.2` is built (`676715bd`, 31 Dec 01:50; self-test 13 rows and 291 tests as root in a pod): a red host suite counts its wrong cases by group, `ram_fill` covers 256 KiB. Every scenario takes it with
   its next image. `REGISTRY.md` (Images, column Kit) says who has which.
3. Carried rounds: 176 of 176 judged runs of eight scenarios repeat, all committed, VanGate's 33 on `vg11` with them. "NOT carried" is a
   finding: read the difference. `qn24-l2` is read: 8 of 9 repeat, the ninth fails for the same cause at an earlier check. The pack of `go6` is a regression run (`REGRESSION.json` in it): a pass that fails now is
   explained before the image is of record. Do the same for `ps22` once its images exist.
4. AquaLine `aql27` (`e9c63996`, 414 tests): `~/lab-runs/aql27/go.sh` builds and flies both levels from 03:30 (368 rows, about 6 h, `~/lab-runs/aql27mx/`), when the personas
   have left room. AquaLine 2's round can start once `l2-first` is as expected.
5. Review `au04`. Its accepted designs become `pass` rows of their scenarios with the next images (VanGate's is in). Brief `w274-cl05` (CargoLog's `grade.py`, 6 pods)
   is written: dispatch at 05:00, limit 07:30. `w275-pb07` (PartiSafe's two statements, no pods) is written too: dispatch with it. Next briefs: the missing pack commands (contract rule 11): HALO, YubiKey, VoltChain,
   GhostTag, UnderDeck, GaraVoce, each before its next image.
6. Rounds after the three chains: AquaLine 2 (`aql27-l2`), MeterLink 1 (150 min) and 2 (`lk18`), GhostTag 2;
   at most six streams with the workers; pass `TOKEN_GUARD`, `TOKEN_END` and `WALL_MIN`.
7. `ps22` clean -> registry entry, `pack-commands.yaml` entry, pairs with node logs, new rounds on four levels
   (the statement changed). Waiting for an image: VanGate `298f1a7d`, UndaVerde `d5d0bce1` (with the text items of its rounds), TurnKeeper's reworded R4 (`498c157f`), HALO `83b7693d`.
8. After every round: `replay_rejected.py` before its numbers are used (five right firmwares had been refused, LEDGER 30 Dec 18:43).
9. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
10. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- The FEP owner token ends today at 11:24; after that no persona round and no DeepSeek worker until a new one is minted.
- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings, now also the STMCAN reset defect: may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog; UI details; CPU governor (sudo card); reboot.
