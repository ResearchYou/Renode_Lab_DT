# Orchestrator status

The state a check-in needs. Rewritten at every check-in (every 2 hours, T3 scheduled task
"Thesis factory check-in"). History goes to `../results/LEDGER.md`, scenario statuses to
`ROADMAP.md`.

Last update: 2026-12-23 11:18 (relay time).

**FEP restarts every day at 04:00 relay time.** The owner said about half an hour; on
2026-12-23 it was down from 04:00 to about 11:10 (first 200 at 11:14). Nothing that talks to
the engine may be running across 04:00: cap or hold work dispatched after about 02:00, and
after the restart check the engine is back before relaunching (`curl /v1/models` on the
tunnel with the owner token).

**Metered provider** (`deepseek/deepseek-flash`): works since 11:00, at most 2 workers at a
time (owner's rule), fallback only. The earlier `Authentication Fails (governor)` was a
missing opencode v2 credential (`opencode auth list`), not a bad key. Balance 4.01 USD at
11:14 (`GET https://api.deepseek.com/user/balance`); read it at every check-in, write the
cost into the ledger, do not dispatch there below 1 USD. The two tasks below started there
while FEP was down and stay there until they end; nothing new goes there while FEP answers.

## Reboot of relay pending (owner, 2026-12-23 11:25)

The owner asked: when the workers now running are done, reboot relay so the system upgrade
takes effect (a year of updates; full upgrade installed 2026-12-23 03:19-03:49, running
kernel 6.14.3, installed 7.3.9; the user systemd manager is still 257.5). Until then:
**dispatch nothing new**; as tasks end, review, commit, push. When the last of the seven
workers and the persona job have ended and every branch is pushed:
1. pre-flight: `/boot/vmlinuz-linux` and `/boot/initramfs-linux.img` dated after the upgrade,
   `/usr/lib/modules/7.3.9-arch1-1` present, the default loader entry points at them,
   `Linger=yes`, `t3code.service` and the tunnels enabled (all true at 11:25);
2. write here "rebooting at HH:MM", commit, push;
3. `systemctl reboot` (allowed without a password: login1 `CanReboot` = yes).
After the reboot (the next scheduled check-in wakes this thread): check `uname -r`, the user
manager's version, `systemd-run --user` (was broken, exit 127), the tunnels, FEP, `lab`
from relay, the opencode credential (`opencode auth list`), then dispatch the next wave.
Two packages were still pending at 11:25 (python-imageio, python-platformdirs): they need
sudo, which asks for a password; the owner's or a secret card.

## Running

**Until the reboot nothing on relay restarts by itself** (stale user systemd manager, exit
127). The FEP tunnel dropped at about 11:55 and is now a hand-started detached ssh (pid in
`ss -ltnp | grep 19132`, log `~/lab-sessions/logs/fep-tunnel-manual.log`); if FEP gives
`http=000` while the exporter says `deepseek_up 1`, start it again with the ssh command of
`systemctl --user cat fep-deepseek-tunnel.service`. sp05 and gt17 died in that drop
("completed without an assistant result"); their worktrees hold uncommitted work:
skypatch: reviewed, goal check passed, committed and pushed (0066845); ghosttag (Dockerfile, entrypoint.sh, run_test.sh, scenario.yaml, `harness/`; one run
`gt17-ref`, which passed 10/10): the reviewer is running gt17's goal check, background job
`gt17-rv-*` runs, outputs `~/lab-runs/gt17/rv-*`. Not relaunched before the reboot.

cloud_s1 ran out of memory about 11:35-11:49 (gnome-software 9 GB, ledger); runs in flight
then may have failed for that reason: check before blaming a worker. bms05 ended its first
turn early ("waiting on the probe run"); it was sent back at 11:33 with a 13:00 stop, new
task id `node:delegated-task:command%3Amcp%3A58f01572-af59-4465-9fa3-c0a0f16ec84e%3Athread-send%3A06f0844b-4bd7-408e-9238-15a7080cf6fc`.

Task ids are `node:delegated-task:command%3Amcp%3A<session>%3Adelegate-task%3A<uuid>`.
Briefs in `~/lab-reports/20261223/briefs/`, reports to `~/lab-reports/20261223/<tag>.md`,
run outputs in `~/lab-runs/<tag>/`. Workers commit in their worktree and do not push; the
reviewer runs the goal check in the brief (with `--collect /workspace/output`), then pushes.

| Tag | Provider | Scenario and task | Brief | Session, uuid | Started, limit |
|---|---|---|---|---|---|
| aql10 | FEP | AquaLine: core level consistent, scenario.yaml, MEASUREMENTS.md; image `aqualine:aql10` | `w2-aql10.txt` | `58f01572-af59-4465-9fa3-c0a0f16ec84e`, 6646ecc1-08fc-4a4a-9a59-41716c368d84 | 11:16, 100 min |
| qn05 | FEP | QuakeNet: image `quakenet:qn05`, labkit harness, run_station.sh fixes, scenario.yaml | `w2-qn05.txt` | `58f01572-af59-4465-9fa3-c0a0f16ec84e`, fb2a9756-e863-48de-ae75-7b997d29d05e | 11:16, 110 min |

Persona round 8 on `yubikey:yk08` is done and written up (6/6 passed, mean SUS 72.5;
`results/personas/yubikey/README.md`). No persona job is running.

Done today (ledger): bms05 (bms 6622ac7, image `bms:bms05`: reference 15/15, starter 3/15),
sp05 (skypatch 0066845), ps04 (ps 7d7f300: validator with 11 of 15 checks, the other four need
new trusted log lines, `docs/VALIDATOR.md`), hc05 (halo 7e3dbce; finding: HALO's `ide/problem/problem.md` is still
the RP2040 placeholder, so its next task is the task statement, before any persona round),
gt16 (ghosttag 105b9f4), yk08 (yubikey ce321a3), qn04 (quakenet
0be236a), SkyPatch launcher fix (skypatch e87b6c0), HALO images `hc04-l1`/`hc04-l2`.

After this wave, per scenario:
- YubiKey: yk-09 from round 8 (brief to write): raise the log level of
  `sysbus.flash_controller` in the trusted `.resc`; cut the TODO comments of `persist_state`
  and `restore_state` down to what must hold and move the steps into hints 3 to 6; glossary
  lines for RM0090, YubiKey, HID, compact; worked example before the rules; one sentence on
  non-atomic erase-then-program. Goal check: reference 28/28, starter fails the same 3,
  fewer than 10 warning lines in the log. Then round 9 with the same six.
- GhostTag: persona round 9 on `gt17`.
- AquaLine: persona round 3 on `aql10` (hints `factory/personas/hints/stm32f4-aqualine.md`).
- HALO: write `ide/problem/problem.md` (placeholder today), rebuild the images, then persona
  round 1 on level 1 with the new hints.
- QuakeNet: mutation matrix, measurements, then a persona round on `qn05`.
- PressGuard: the four checks the validator cannot compute yet (trusted log lines per
  `docs/VALIDATOR.md`), then starter and image. VoltChain: re-run the reference native suite (95 checks) after the
  `derate_discharge_temp_da` extraction, then scenario.yaml, hints, measurements, mutations. SkyPatch: the three-station
  stall and the polling test station (`rv-sp-n3-v120-stdin`).

Reviewer work done while the engine was down (ledger, check-ins 05:14 to 09:14):
- SkyPatch: `run_gateway.sh` default and memory fixed and pushed (`rv-sp-n1-default`: PASS,
  0.77 GB). Three stations still fail: no transfer starts (`rv-sp-n3-v120-stdin`, all
  `bytes=0` at 120 virtual s) and the run takes 1083 s wall. sp05 (`c-sp05.txt`) keeps the
  rest of its task; the multi-station stall and the polling test station are the task after.
- Persona history rebuilt from the cluster: `results/personas/RECOVERED-ROUNDS.md`. AquaLine
  had two rounds before the wipe, so its next round is round 3.

Reviewer work still open: the AquaLine core-level finding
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
