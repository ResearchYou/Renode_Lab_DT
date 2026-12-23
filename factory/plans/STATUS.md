# Orchestrator status

The state a check-in needs. Rewritten at every check-in (every 2 hours, T3 scheduled task
"Thesis factory check-in"). History goes to `../results/LEDGER.md`, scenario statuses to
`ROADMAP.md`.

Last update: 2026-12-23 11:05 (relay time).

**FEP restarts every day at 04:00 relay time and is down for about half an hour** (owner, 2026-12-23). Nothing that talks to the
engine may be running across 04:00: cap or hold work dispatched after about 02:00, and after
the restart check the engine is back before relaunching.

**FEP is down since the 04:00 restart on 2026-12-23** (11:00: no reply on the tunnel, both
engines down on the cloud_s3 exporter). First thing every check-in: `curl /v1/models` on the
tunnel with the owner token; when it returns 200, relaunch the rest of the table below on FEP.

**The metered provider works since 11:00** (`deepseek/deepseek-flash`, at most 2 workers at
a time, owner's rule). The earlier `Authentication Fails (governor)` was a missing
credential, not a bad key: opencode v2 does not read the old `auth.json`; the owner gave the
key through a secret card and it is registered (`opencode auth list` shows DeepSeek). The
account had 4.31 USD at 11:00: read the balance (`GET https://api.deepseek.com/user/balance`)
at every check-in, write what the two workers cost into the ledger, and stop dispatching
there below 1 USD.

Running since 11:00 on the metered provider (session `bfea6d0f-5c6f-47b3-9a2a-f6b85ff9a6d9`,
task ids `node:delegated-task:command%3Amcp%3A<session>%3Adelegate-task%3A<uuid>`):

| Tag | Brief | uuid | Limit |
|---|---|---|---|
| qn04 | `c-qn04.txt` | 425bd2b8-2a82-4df6-a0a3-bb89d344b63f | 110 min, 12 runs |
| ps04 | `w1-ps04.txt` | 7f683141-3b8b-48c2-a8ea-2efbd0419dd0 | see brief |

Still to launch (on FEP when it answers; on the metered provider two at a time, next in
order: bms05, sp05, aqualine, halo; briefs in `~/lab-reports/20261223/briefs/`):

| Tag | Brief | Worktree holds (uncommitted) |
|---|---|---|
| qn04 | `c-qn04.txt` (same) | half-written starter: CMakeLists changed, `main.c` deleted, new `app.overlay`, `include/`, `prj.conf`, `src/`, `tests/`; no cluster run yet |
| ps04 | `w1-ps04.txt` plus the same continuation paragraph | nothing (a `__pycache__`) |
| sp05 | `c-sp05.txt` (the w1 brief plus what the reviewer already fixed) | clean; `run_gateway.sh` fix committed |
| bms05 | `w1-bms05.txt` | nothing |
| aqualine | to write: core-level validator finding (`as-aql-image-reference-core`: reference fails `corrupt-frame-rejected`, `busy-retry`, `noise-resync`), contract inventory, measurements | clean |
| halo | to write: contract inventory, hints.md, then a persona round on `hc04-l1` | clean |
| personas | YubiKey level 3 on `yubikey:yk08` (make the surface `~/lab-sessions/surfaces/yubikey-yk08` first, the way `yubikey-bt02` was made), 60-minute sessions, 20-minute blocks: all six personas (Andrei's pass at run 1 was on `bt02`). Void sessions are in `~/lab-sessions/void/` | |

gt16 is done: the cut worker had written everything; reviewed against the goal check
(manifest fields, 10 check labels equal to the validator's, 8 hints, every number equal to
`metrics.json` of gt16-ref, gt16-starter and the as-gt ARM builds) and pushed as ghosttag
105b9f4. GhostTag's next step is results.json through labkit, then persona round 9.

HALO: `halo:hc04-l1` and `hc04-l2` verified (reference 11/11 on both, starters 9/11 and
7/11; ledger).

yk08 is done (ledger, check-in 09:14): the cut worker had written it all; goal check a-e
passes on image `yubikey:yk08`; yubikey ce321a3 pushed. gt16 likewise (ghosttag 105b9f4).

Reviewer work done while the engine is down (ledger, check-ins 05:14 to 09:14):
- SkyPatch: `run_gateway.sh` default and memory fixed and pushed (`rv-sp-n1-default`: PASS,
  0.77 GB). Three stations still fail: no transfer starts (`rv-sp-n3-v120-stdin`, all
  `bytes=0` at 120 virtual s) and the run takes 1083 s wall. sp05 (`c-sp05.txt`) keeps the
  rest of its task; the multi-station stall and the polling test station are the task after.
- Persona history rebuilt from the cluster: `results/personas/RECOVERED-ROUNDS.md`. AquaLine
  had two rounds before the wipe, so its next round is round 3.

Reviewer work still open without workers: the quakenet half-written starter (read it against
qn04's goal check before relaunching); the AquaLine core-level finding
(`as-aql-image-reference-core`); GhostTag results.json through labkit (same pattern as
yubikey `harness/lab_results.py`).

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
- `~/workhorse/run-task-renode.sh` (replaced by `factory/personas/run-block.sh`);
- the goal-check scripts (`goals/lib.sh`);
- the quad (UnderDeck) and CAN (VanGate) work after their pushed spike branches, if any.

Newer than the recovered trees and not applied (debug uploads of tasks cut mid-way):
`hc03-dbg6` and `hc03-ref-l2` (HALO level 2 firmware), in `~/lab-recovery/uploads`.

## Earlier waves

Task ids are `node:delegated-task:command%3Amcp%3A<session>%3Adelegate-task%3A<uuid>`.
Wave 0 (assessments, session `67de914c-0ad8-488e-a432-8f38090ef92e`): all eight in the
ledger; as-aql and as-halo were cut at 04:00 and their rows were written from their runs.
Wave 1 (session `91682230-4efc-411f-8660-b413308bf23e`, started 03:50): all six failed at
04:00 with `ECONNRESET`; nothing to collect from the tasks, only from the worktrees (table
above). Workers commit in their worktree and do not push; the reviewer runs the goal check
in the brief, then pushes.

## Next (in order)

1. Relaunch table above, as soon as the engine answers.
2. Persona launcher: done (`factory/personas/run-block.sh`, 0be73a2). Start sessions with
   `PATH=~/lab-sessions/venv/bin:$PATH python factory/personas/session.py start ...`.
3. SkyPatch with three stations: why no transfer starts (`rv-sp-n3-v120-stdin`), and the
   test station's polling loop (9 wall s per virtual s). One worker task after sp05.
4. Persona rounds: AquaLine round 3, YubiKey level 3 on `yk08`, GhostTag round 9 on `gt15`.
5. Reconstruct the 12-15/12-16 ledger rows from `/srv/lab/runs`: persona runs done
   (`RECOVERED-ROUNDS.md`); goal-check runs `g<epoch>-*` still to do.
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
