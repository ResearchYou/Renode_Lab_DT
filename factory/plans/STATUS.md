# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 04:45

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
| `DAY31C` | from 05:00: `mp15-l1`, `mp15-l2` (MedPanel's first rounds), then `qn24-l2` once `~/lab-runs/qn24l2/PROMOTED` exists; two sessions at a time | `~/lab-sessions/logs/chain-day31c.sh` | last launch 09:45 |
| `DAY31D` | from 05:00: `aql27-l2` if `l2-first` passed (else after `lk18-l2`), `lk18-l2`, `lk18-l1`; two sessions at a time | `chain-day31d.sh` | the same |
| `cl05` | CargoLog's `grade.py` (brief `w274`, DeepSeek since 04:45, 6 pods); task `...c40bae18-b53d-4f1b-aab2-f2763855fd23` | `~/lab-wt/cargolog-scn` | 07:30 |
| `ss01` | SlideStage: spec and host model (brief `w279`, DeepSeek since 04:45, no pods); task `...ff20c21f-1654-4551-978c-3b47f3d402a5` | `~/lab-wt/slidestage-spec` | 09:30 |

Flights (each has an `orch.log` and, at the end, `compare-l<level>.txt`; `touch STOP` in its directory stops it):

| Flight | What | Commit |
|---|---|---|
| `~/lab-runs/qn24l1/` | QuakeNet `qn24` level 1, last 132 rows at 5 pods since 02:08, to about 06:00; level 2 is clean (mismatch 0 over its three directories, margins in `~/lab-scratch/qn24-l2-margins.json`). Then docs, registry, pack command, `touch ~/lab-runs/qn24l2/PROMOTED` | `b2261507` |
| `~/lab-runs/aql27mx/` | AquaLine `aql27`, both levels, 368 rows since 03:06, about 6 h; the eight reference rows pass | `e9c63996` |
| `~/lab-runs/ps22mx/` | PressGuard `ps22`, 542 rows on four levels, about 10 min a row. Level 4 is parked (4 rows kept, 148 in `left-l4.tsv`), levels 1 to 3 are parked at 04:52; all resume with 12 pods when chains C and D are done, 11:00 at the latest | `f95c0cdd` |
| `~/lab-runs/ps22s/` | eight more rows of `ps22` (the design that stays stopped, seeds 3 and 14, four levels), with the resumed flight | `f95c0cdd`, patch of `e62266e3` |
| `~/lab-runs/uv18mx/` | UndaVerde `uv18`, three levels, 130 rows, one pod a level from 07:35 (after QuakeNet's level 1) | `f2b7ac3e` |

**Who gets the cluster** is decided by `~/lab-runs/queue-day31.sh` (log `queue-day31.log`, stop with `queue-day31.stop`): from 05:00 to the token's end four persona sessions (2 GiB each) and `cl05` go first. Until QuakeNet ends (about 06:00) there is
room for one or two of `cl05`'s pods. `~/lab-scratch/park.sh FLIGHT TAG "LEVELS"` gives a flight's pods back and keeps its finished rows, `unpark.sh` flies the rest and compares all directories.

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
4. AquaLine `aql27` clean -> margins, registry, pack-commands entry (drop `expected_commit`), old sessions carried. Its level 2 round starts by itself in chain D.
5. `au04` is closed (LEDGER 03:35). Workers, two at a time beside the four persona sessions. `cl05` and `ss01` are out. When `cl05` ends `w275-pb07` (PartiSafe's two statements), then `w277-pk-five`, `w276-pk-halo`,
   `w278-pk-gara` (missing pack commands and entries), all without pods, last dispatch about 09:00, limit at most 10:50. After the token's end they go to Sonnet, two at a time. VoltChain's entry is written.
6. Rounds after chains C and D: GhostTag 2, UndaVerde 1 to 3 on `uv18`, PressGuard 1 to 4 on `ps22`;
   at most six streams with the workers; pass `TOKEN_GUARD`, `TOKEN_END` and `WALL_MIN`.
7. `ps22` clean -> registry entry, `pack-commands.yaml` entry, pairs with node logs, new rounds on four levels
   (the statement changed). Waiting for an image: VanGate `298f1a7d`, TurnKeeper's reworded R4 (`498c157f`), HALO `83b7693d`.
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
