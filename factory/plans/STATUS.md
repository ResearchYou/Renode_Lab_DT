# Orchestrator status

The state a check-in needs. Rewritten at every check-in (every 2 hours, T3 scheduled task
"Thesis factory check-in"). History goes to `../results/LEDGER.md`, scenario statuses to
`ROADMAP.md`.

Last update: 2026-12-23 03:30 (relay time), check-in 0 (restart after the wipe).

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

Wave 0, started 03:25: state assessments, read-only, 90-minute cap, report to
`~/lab-reports/20261223/<name>.md`. Task ids are
`node:delegated-task:command%3Amcp%3A67de914c-0ad8-488e-a432-8f38090ef92e%3Adelegate-task%3A<uuid>`.

| Tag | Scenario | uuid |
|---|---|---|
| as-aql | aqualine | 3c279115-2b8d-44a0-a143-402e04738813 |
| as-halo | halo | 3dffc3c3-5f6a-4d49-880e-6b6d05111314 |
| as-gt | ghosttag | 4464b12f-9751-4aea-b533-a6c401347194 |
| as-yk | yubikey | 897f0f86-5f9d-417f-b1d6-5c950e3f546f |
| as-bms | bms | 94080d63-85de-428d-bdce-81801c7a09f5 |
| as-ps | ps | 7e0c0d15-c659-4fbb-8983-c4b93b884f9c |
| as-qn | quakenet | dbddab72-2e19-4670-a48d-08685cc49d64 |
| as-sp | skypatch | b0bd7e6f-c31f-4de3-bde0-53709bb67f25 |

Review at the next check-in: spot-check two run ids per report against
`cloud_s1:/srv/lab/runs/<id>/log.txt`, then fold the results into LEDGER and ROADMAP.

## Next (in order)

1. Fold the eight assessments into LEDGER and ROADMAP; pick each scenario's next build task
   from its report and dispatch wave 1 with a goal check per task.
2. Rebuild the persona launcher (the lost `run-task-renode.sh`): one opencode block per call,
   locked-down config, own database per session; then run the harness tests
   (`factory/personas/tests`) and one live probe session. Reviewer's job, not a worker's.
3. Persona rounds, most finished scenarios first: AquaLine round 1 (hint ladder exists),
   YubiKey level 3 on `bt02`, GhostTag round 9 on `gt15`, HALO level 1.
4. Rebuild the goal-check helper (unique job names per check; `[1-9][0-9]* (failed|failures|error)`
   as the failure pattern) and give every wave-1 brief a goal script.
5. Reconstruct the 12-15/12-16 ledger rows from `/srv/lab/runs` (persona `p-*` runs first).
6. Scenarios not started: VanGate (CAN gateway) and UnderDeck (quad) from their spikes, then
   specs for the `idea` rows of the roadmap.

## Questions for the owner

- `.git-credentials` is tracked in this repository on every branch since March 2026 (the
  recovered aqualine, halo, ghosttag and yubikey trees no longer carry it). Rotate the token
  and remove the file from the remaining branches?
- Worker model: the self-hosted FEP engine is the default. Is the hosted
  `deepseek/deepseek-flash` allowed as a fallback when FEP is down, and is there a cap on
  parallel workers (the last setup ran ten)?
- Should the `*/recovered` branches become the canonical scenario branches of `BRANCHES.md`
  (`stm32f4-multi/modbus-water-plant` and so on) once each passes its assessment?
