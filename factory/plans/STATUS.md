# Orchestrator status

The state a check-in needs. Rewritten at every check-in (every 2 hours, T3 scheduled task
"Thesis factory check-in"). History goes to `../results/LEDGER.md`, scenario statuses to
`ROADMAP.md`.

Last update: 2026-12-23 04:47 (relay time).

**FEP restarts every day at 04:00 relay time and is down for about half an hour** (owner, 2026-12-23). Nothing that talks to the
engine may be running across 04:00: cap or hold work dispatched after about 02:00, and after
the restart check the engine is back before relaunching. Not a reason to use the metered
provider.

State at 04:03: the 04:00 restart is in progress (tunnel refuses, `deepseek_up 0`). Cut by
it: qn04 and bms05 (failed, `ECONNRESET`; quakenet's worktree holds an uncommitted half-written
starter, keep it), as-aql and as-halo (rows written from their runs), probably yk08, gt16,
ps04, sp05 and the persona round as well. When the engine answers again: read each task's
status, keep what its worktree holds, and relaunch the cut ones with "continue from the
worktree" added to the same brief. Persona sessions that ended on launcher errors are void:
move them out of `results/personas/yubikey/` and rerun.

HALO: `run_eval.sh` fixed (halo 6baf812); `halo:hc04-l1` and `hc04-l2` verified at 04:14
(reference 11/11 on both, starters 9/11 and 7/11; ledger). HALO's next task is the contract
inventory the cut assessment never wrote, then hints and a persona round on level 1.

All six wave-1 workers failed at 04:00 with `ECONNRESET` (uncommitted work left in the
worktrees: yubikey 6 files, ghosttag 5, ps 1, quakenet a half-written starter, skypatch and
bms none). The five YubiKey persona sessions died with no tokens and were moved to
`~/lab-sessions/void/`.

State at 04:47: the engine is still down, 47 minutes after the restart (probed every 30 s
from 04:37 to 04:46: the tunnel listens on 19132 but gets an empty reply; exporter on
cloud_s3 has `deepseek_up 0`, router, gateway and both workers 0). The 04:36 one-off
relaunched nothing. Nothing is running. **The next check-in does the relaunch** once
`/v1/models` answers 200: the six wave-1 tasks with "continue from what the worktree already
holds" added to the same brief, the AquaLine and HALO wave-1 tasks, and the five YubiKey
persona sessions (Ana, Cristian, Ioana, Darius, Sofia). Not on the metered provider.

## Where things are

| What | Where |
|---|---|
| Hub checkout (this branch, `dev/scenario-factory`) | `~/Renode_Lab_DT-factory` |
| Scenario worktrees | `~/lab-wt/<name>` on branch `<name>/recovered`: aqualine, halo, ghosttag, yubikey, bms, ps, quakenet, skypatch |
| Cluster runner | `lab` on PATH (`factory/bin/lab`), verified from relay with run `relay-labkit-tests` |
| Worker rules | `factory/WORKERS.md`; briefs of the day in `~/lab-reports/<date>/briefs/` |
| Worker reports | `~/lab-reports/<date>/<name>.md`, run outputs in `~/lab-runs/<tag>/` |
| Recovery copies | `~/lab-recovery/contexts` (every image's source tree) and `~/lab-recovery/uploads` (every run's upload), copied from `cloud_s1:/srv/lab` |
| Workers | DeepSeek V4.1 Flash on the FEP engine through opencode: `delegate_task` with `providerInstanceId: opencode`, model `fep_deepseek_v41/deepseek-ai/DeepSeek-V4.1-Flash` |

## What the wipe took and what came back

The orchestrator host (home `/home/cez`) was wiped after 2026-12-16 20:56. Origin had
everything up to 2026-12-15 12:55. Recovered from the cluster and pushed on 2026-12-23:

| Branch | Source | Commit |
|---|---|---|
| `aqualine/recovered` | build context `aqualine:aql09b` (12-16 20:35) | a042102 |
| `halo/recovered` | build context `halo:hc03-l2` (12-16 20:18) | fefd747 |
| `ghosttag/recovered` | build context `ghosttag:gt15` (12-16 19:49) | 88083d5 |
| `yubikey/recovered` | build context `yubikey:bt02` (12-16 12:59) | 53422d5 |
| `bms/recovered` | upload `bms04b-starter` (12-16 20:40): firmware, reference, trusted | b91562b |
| `ps/recovered` | upload `ps03e2-ref-s1` (12-16 20:47): reference, trusted | 9cfd32b |
| `quakenet/recovered` | upload `qn03a2-host1` (12-16 20:56), on `master-restructure` | 4d862c6 |
| `skypatch/recovered` | upload `sp04a4-three` (12-16 20:50): `trusted/` only, on `master-restructure` | 53c64e2 |
| `dev/scenario-factory` | uploads `personas-report-ptr`, `cz-labpack`: persona harness, lab runner | 509c68d |

Still lost:
- the ledger rows, roadmap statuses and persona results written after 12-15 12:55 (the raw
  runs are in `cloud_s1:/srv/lab/runs/`: `p-*` persona runs, `g<epoch>-*` goal checks);
- `~/workhorse/run-task-renode.sh`, the opencode launcher `factory/personas/session.py`
  calls (and `sandbox-launcher.sh` wraps), so persona sessions cannot run yet;
- the goal-check scripts (`goals/lib.sh`);
- the quad (UnderDeck) and CAN (VanGate) work after their pushed spike branches, if any.

Newer than the recovered trees and not applied (debug uploads of tasks cut mid-way):
`hc03-dbg6` and `hc03-ref-l2` (HALO level 2 firmware), in `~/lab-recovery/uploads`.

## Running

Task ids are `node:delegated-task:command%3Amcp%3A<session>%3Adelegate-task%3A<uuid>`.

Wave 0 (assessments, session `67de914c-0ad8-488e-a432-8f38090ef92e`), still running at 04:05:

| Tag | Scenario | uuid |
|---|---|---|
| as-aql | aqualine | 3c279115-2b8d-44a0-a143-402e04738813 |
| as-halo | halo | 3dffc3c3-5f6a-4d49-880e-6b6d05111314 |

Done and in the ledger: as-yk, as-gt, as-ps, as-qn, as-sp, as-bms.

Wave 1 (session `91682230-4efc-411f-8660-b413308bf23e`), started 03:50, briefs in
`~/lab-reports/20261223/briefs/w1-<tag>.txt`, reports to `~/lab-reports/20261223/<tag>.md`.
Workers commit in their worktree and do not push; the reviewer runs the goal check in the
brief, then pushes.

| Tag | Scenario | Task | uuid |
|---|---|---|---|
| yk08 | yubikey | labkit results.json, build-failure report, scenario.yaml, hints.md; image `yubikey:yk08` | 78cf8fd9-1704-4719-9d83-9a42f1a59297 |
| gt16 | ghosttag | contract documents: scenario.yaml, SCENARIO.md, hints.md, MEASUREMENTS.md | f3c0f6c0-1f04-4ecf-aace-4aa65f579f95 |
| ps04 | ps | validator for the spec's checks through labkit, fixtures; run_plant.sh fix | e58cbb44-7f51-4ea7-b7d6-189c43e5de79 |
| qn04 | quakenet | starter, problem.md, hints (core level) | a7fb94ee-3ca5-48a0-8d61-2a31044dbef7 |
| sp05 | skypatch | run_gateway.sh default, validator on synthetic logs | 5f32de06-5919-4bb7-b4fa-b77724f22698 |
| bms05 | bms | image `bms:bms05` and labkit harness; starter native tests compile | a4b3baef-00b2-4f7c-9528-6d4faf6071dd |

Persona round, YubiKey level 3 on `yubikey:bt02`, 60-minute sessions (started 04:00 as one
background shell command of the orchestrator, id `blnf7vvfg`; logs `~/lab-sessions/logs/yk9-*.log`,
results `factory/results/personas/yubikey/bt02--*`): Ana, Cristian, Ioana, Darius, Sofia.
Andrei already passed at run 1 (probe). When it ends: write the round into
`results/personas/yubikey/README.md` and the ledger, commit.

## Next (in order)

1. When as-aql and as-halo report: ledger rows, then one wave-1 task each (AquaLine is the
   most finished scenario: measurements and a persona round; HALO: finish level 2 from
   `hc03-dbg6`).
2. Persona launcher: done (`factory/personas/run-block.sh`, 0be73a2). Start sessions with
   `PATH=~/lab-sessions/venv/bin:$PATH python factory/personas/session.py start ...`.
3. SkyPatch three-station memory (as-sp-gw-n3-v120 OOM at 4 GiB): a five-minute reviewer
   probe first; the ledger says Renode leaks only when started with `--console` and stdin
   closed.
4. Persona rounds: AquaLine round 1, YubiKey level 3 on `yk08`, GhostTag round 9 on `gt15`.
5. Reconstruct the 12-15/12-16 ledger rows from `/srv/lab/runs` (persona `p-*` runs first).
6. Promote each `*/recovered` branch to its canonical name once its wave-1 goal check passes
   (owner agreed, 2026-12-23). Main stays a barebones blueprint.
7. Scenarios not started: VanGate (CAN gateway) and UnderDeck (quad) from their spikes, then
   specs for the `idea` rows of the roadmap.

## Owner decisions (2026-12-23)

- Workers: FEP by default; the metered official DeepSeek provider only as a fallback and
  then at most 2 workers at a time.
- `*/recovered` branches may become the canonical scenario branches. The main branch must
  stay a barebones setup that is the blueprint for new scenarios.
- `.git-credentials` (a Gitea login, in a public GitHub repository): removed from the tips of
  ps, quakenet, skypatch (aqualine, halo, ghosttag, yubikey never carried it after recovery;
  bms after its assessment ends); PR #3 removes it from `master-restructure`. Rotation and
  any history purge are the owner's.
