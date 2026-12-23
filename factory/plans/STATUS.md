# Orchestrator status

The state a check-in needs. Rewritten at every check-in (every 2 hours, T3 scheduled task
"Thesis factory check-in"). History goes to `../results/LEDGER.md`, scenario statuses to
`ROADMAP.md`.

Last update: 2026-12-24 00:30 (relay time).

**FEP restarts every day at 04:00 relay time.** The owner said about half an hour; on
2026-12-23 it was down from 04:00 to about 11:10 (first 200 at 11:14). Nothing that talks to
the engine may be running across 04:00: cap or hold work dispatched after about 02:00, and
after the restart check the engine is back before relaunching (`curl /v1/models` on the
tunnel with the owner token).

**FEP owner token: 24 hours, minted by the owner by hand, no timer on relay.** The current
one expires 2026-12-24 11:04 (decode the second dot-separated part for `exp`; never print the
token). T3's opencode server reads it once at start: a server older than the last mint fails
every delegate with `unauthorized` when the older token expires (12:29 today). Then: with no
worker running, kill `opencode serve --hostname=127.0.0.1 --port=...` and probe again. Tell
the owner at the check-in before the expiry.

**The engine is the factory's bottleneck (measured 18:07 to 18:54).** `factory/bin/fep-probe.py`
(a 300-token streamed request) waited for its first token: 74, 81, 80 s with nine streams
open (six workers, three persona sessions), 108 s with eight, and 133, 134 s with five
(workers only, after the persona sessions were paused). In the morning, with one or two
streams, it answered at once at 31 tok/s. `/health` says `ready_workers: 2`. Working model,
not proven: the engine serves two requests at a time and queues the rest, and a worker
request with a long context takes 30 to 60 s, so the wait is about (open streams / 2) x that
and does not fall until the stream count is near two. One persona session sends 0.9 to 1.7
million input tokens.
Second look (19:36 to 21:16): the probe's first token came after 0.9, 2.1, 0.2, 0.2 and
0.2 s with three, two, three, four and five workers open. So the two-at-a-time model does not
explain 116 s with four workers at 19:14 and 0.2 s with four at 21:14. What differs: by 19:36
the three persona sessions had been stopped for 50 minutes and two long-running workers (qd02,
bms09) had moved from reading to short steps. Not separated yet: persona sessions (very long
contexts, sent again at every step) against some other load on the engine in the afternoon.
Rules now: run the probe before adding a worker or a persona session; add one only when the
first token comes within 5 s, add none above 30 s; at most six workers; judge a worker by its
progress, not its minutes. Persona rounds still run in a window without a worker wave, for a
second reason: persona minutes are wall time, and runs waiting behind the 16-CPU quota that
six workers fill would be charged to the persona. When a round starts, start two sessions,
probe after ten minutes, then add two at a time.

**Metered provider** (`deepseek/deepseek-flash`): works since 11:00, at most 2 workers at a
time (owner's rule), fallback only. Balance 3.45 USD at 21:14 (unchanged since 13:14)
(`GET https://api.deepseek.com/user/balance`); read it at every check-in, write the cost into
the ledger, do not dispatch there below 1 USD, nothing new there while FEP answers.

## Relay rebooted at 12:57, back at 12:59 (owner's request)

All checks passed at 13:00: kernel 7.3.9-arch1-1, systemd 262.3, `systemd-run --user` exit 0,
`fep-deepseek-tunnel.service` owns port 19132, the three `t3-tunnel-cloud_s*` services,
cloudflared and t3code running, FEP `/v1/models` 200, delegate probe "ok", `lab run` from
relay (`postboot-1300`), `opencode auth list` shows DeepSeek, no pending package. Services
restart by themselves again.

## Running (six workers at 00:25 on 24 Dec; engine answers in 0.2 s)

Task ids are `node:delegated-task:command%3Amcp%3A<session>%3Adelegate-task%3A<uuid>`,
session `a3633ad1-eb1d-4478-8b61-e38d75914281` for all. Briefs in `~/lab-reports/20261223/briefs/`, reports to
`~/lab-reports/20261223/<tag>.md`, run outputs in `~/lab-runs/<tag>/`. Workers commit in
their worktree and do not push; the reviewer runs the goal check in the brief (with
`--collect /workspace/output`), then pushes. A worker that ends early is sent back with
`t3_thread_send` (threadId = the child thread id).

Since 19:14: ps08, ps07, qd02, hc09 and qn07 reported, were rerun and are accepted and
pushed (ledger). Worker cap is now set by the probe, not by a count: add a worker only when
`fep-probe.py` shows the first token within 5 s, add none above 30 s, at most six (the
namespace quota of 16 CPUs is the second limit: runs queue behind it). Progress at 21:14:
bms09 at part 5 of 5 (commit a6beefe), aql12 14 runs done, qd03 15 changed files, ps09
running its first mutants. Nothing is dispatched after about 01:30 (engine restart at 04:00).

| Tag | Provider | Scenario and task | Brief | uuid | Limit |
|---|---|---|---|---|---|
| vg02 | FEP | VanGate: shift changes so every requirement is visible at any gateway phase (longer F2 with a wrong speed, F6-F8, SoC ramp, signed `PackPower`), the reference gateway without diagnostics (`reference/gw/`, rules R1-R5), `check_gw.py` judging from the trusted logs with measured clock bands, phase sweep of seven phases, 19 mutants each tied to an item; dispatched 00:21 | `w10-vg02.txt` | c0f66d37-9f78-4e56-915c-05b8dd2ff8ae | stop 03:35 |
| aql13 | FEP | AquaLine: `crc-valid` and `response-timeout` fail a correct PLC at some poll phases (fix, unit tests, six-phase sweep of the reference); then the requirements the plan never exercises, one at a time; image `aqualine:aql13`; dispatched 21:59 | `w8-aql13.txt` | 669116f3-4e11-43bb-a043-a715c777257d | 220 min |
| qd05 | FEP | UnderDeck: battery voltage drawn per run plus a steady-state condition so that no-integral controllers fail (family of 15 on four seeds), then the mutation matrix (22 reference mutants, 4 starter shortcuts, kills from flight checks only); image `underdeck:qd05`; dispatched 22:42 | `w9-qd05.txt` | bd9170a9-066c-4daa-b20c-3ce959ec608d | 230 min |
| ps09 | FEP | PressGuard: mutation matrix of 24+ mutants where a kill must come from a run check, boundary cases drawn into the trusted plan (two-hand 520-580 ms and its mirror); image `pressguard:ps09`; dispatched 20:47 | `w7-ps09.txt` | 96d4473c-b706-4a72-9354-eb3f27e185ee | 240 min |
| hc11 | FEP | HALO: finish hc10 from 30bb2a3 (`wip/halo-hc10`): calibration cost back inside `meteo_calibrate` instead of the link interrupt, then the whole hc10 goal check on images `hc11-l1/-l2`; dispatched 00:21 | `w10-hc11.txt` | b1e68c1b-938a-4f7d-ab17-127b975394f7 | stop 03:30 |
| sp07 | FEP | SkyPatch: where the wall time of a run goes (10 kHz tick, per-byte sleeps, 250 us polling loops, the driver's 1 ms slices), one change per 20-second run, then the combination that keeps the air behaviour; target 120 virtual s in 300 s of wall; table of shift length against image size; one run at a time on 2 CPUs; dispatched 00:30 | `w10-sp07.txt` | b8b94ecd-de00-4a2c-b4c3-b050f5d9bf6e | stop 03:30 |

HALO persona round 2 (level 2, `hc07-l2`) is done and written up: 6/6, no hints, mean SUS
69.2. Finding: level 2 passes with only one of its three bugs repaired (18 and 27 changed
lines), and `trusted/mutations/EXPECTED` had listed two surviving mutants as expected; task
hc08. Rule from now on: a mutation table passes only when every mutant that puts a specified
bug back fails a check; survivors are defects.

**Run times on this cluster depend on how busy the node is (measured 14:25-14:37).** The
same image and firmware (QuakeNet reference, `quakenet:qn06`, k8s-worker1): 519 s of Renode
and 602 CPU-seconds on a quiet node (`freq-a-plain`), 169 s and about 207 CPU-seconds with a
busy loop running next to it (`freq-b-burner`). The three nodes use `intel_pstate` with the
`powersave` governor; Renode's machine threads sleep and wake many times a second, and the
cores stay slow for such work. Consequences: (1) wall times and CPU-seconds in every
`MEASUREMENTS.md` so far are valid only as "on this cluster at that load"; (2) time limits
in goal checks must not be judged from a single run until the governor is fixed; (3) the
"fast" closed-stdin Renode mode was fast because its spinning thread kept the cores awake.
Fix is the owner's (root on the nodes): governor `performance`. Until then: QuakeNet's
default stays `hold-plain`, and timing claims carry the node and load.

QuakeNet round 1 is written up for the three finished sessions
(`results/personas/quakenet/README.md`); its fixes are in `qn07` (09be3d5, reviewed, pushed).
Reviewed and pushed since 21:17 (ledger): qd03, aql12, bms09 (image `bms09k`, baseline declared),
qd04 (image `underdeck:qd04`). Persona rounds are planned for the morning of 24 Dec after the
04:00 engine restart, when no worker wave runs: QuakeNet 2 (`qn07`), GhostTag 13 (`gt19`),
HALO 3, VoltChain 1 (`bms09k`), PressGuard 1, UnderDeck 1 (`underdeck:qd04` or qd05).

Persona rounds: GhostTag round 12 on `gt18` is done; its fixes are in `gt19` (reviewed, pushed
605cb65), so round 13 runs on `gt19` when the engine has room (see the saturation rule above). QuakeNet
round 1 on `qn06`: three sessions finished (Andrei passed with one hint, Cristian passed,
Darius ran out of time with one run: the first failed session and the first hint taken in
any round today); the other three were killed at 17:16 by the 2-hour limit of the
orchestrator's own background shell and were restarted at 17:17 **detached** (`setsid nohup`,
logs `~/lab-sessions/logs/qn1b-*.log`, last line `<persona> exit=<rc>` when done). Write the
round up when those three have ended (`results/personas/quakenet/qn06--*`). Rule: persona
rounds are always launched detached; a killed session continues with `session.py resume`
(since 18:30). Order of the next rounds (surfaces `quakenet-qn07`, `halo-hc09-l1`, `halo-hc09-l2`,
`pressguard-ps08` are being extracted since 21:17; hint ladders synced, HALO level 1 gets
hints 1-8 only): QuakeNet round 2 on `qn07` with all six personas (the three paused `qn06`
sessions are not resumed: the statement changed under them; they stay as round 1 data),
GhostTag round 13 on `gt19`, HALO round 3 on `hc09` (or on hc10 if it lands first), AquaLine
round 4 on `aql13` (not `aql11`: two of its bus checks depend on the poll phase, ledger), VoltChain round 1 after bms09 (`--check-cmd 'cd /workspace/firmware/tests
&& make && ./test_bms'`, 240/30, timeout 1200), PressGuard round 1 after ps09.

AquaLine persona round 3 on `aql10` is done and written up (6/6, no hints, mean SUS 74.2;
`results/personas/aqualine/README.md`); main finding: the level is a control exercise (four
functions) while the manifest's learning goals describe a Modbus exercise; task aql11.

Persona rounds done and written up today: YubiKey 8 and 9, GhostTag 11 (`gt17`, 5/5, task
gt18), HALO 1 (`hc06-l1`, 6/6 in one block, mean SUS 67.5, task hc07), AquaLine 3. In all five every
persona passed and none took a hint: the rounds find unclear text, misleading configuration
and grader holes, not difficulty (see the note at the end of
`results/personas/halo/README.md`). Launch GhostTag rounds with
`--check-cmd '/workspace/scripts/check.sh /workspace/firmware'`.

`bms07-rv-ref` (reference on the final `bms:bms07` digest) passed 15/15.

cloud_s1 ran out of memory about 11:35-11:49 (gnome-software 9 GB, ledger); `packagekitd`
(root) still runs there. If runs fail in bunches, look at `free -m` on cloud_s1 first.

Done today (ledger): hc08 (halo 946b38d, images `hc08-l1/-l2`: every level-2 bug put back alone fails;
`no_lock` is an equivalent mutant), bms08 (bms b943e46: matrix of 16 mutants, 5 survive), yk11 (yubikey f9bca9c: 15 mutants, 13 killed, survivors `ring_7` and
`cmd_before_crc`, 19 of 29 checks never killed; `docs/MEASUREMENTS.md`), qd01 (quad dc55d9d:
trusted plant, C# against Python model within 0.07 mm over 50 s), ps05 (ps c0503f2: validator with all 15 checks, 102 tests, four mutants each
killed by its own check; reference 15/15 in 366 s), aql11 (aqualine fc4a741, image `aqualine:aql11`: honest manifest, native control
tests, labelled report details), rmode (quakenet b69876c, image `quakenet:qn06`: held stdin with
`--plain`), gt18 (ghosttag 90651a8, image `ghosttag:gt18`: the dead starter gets 1 of 10 instead
of 3, uncertain-slot diagram and example, gateway logs in the report), hc07 (halo, images `halo:hc07-l1`/`-l2`: the image level is in the seeded
`prj.conf`, LEVEL.md, per-level estimates in the manifest), yk10 (yubikey b89eed9, image `yubikey:yk10`: 29th check `flash_wear`, mutation
`erase_every_auth` fails only it), bms07 (bms be79cda, image `bms:bms07`: real task statement, `renode/README.md`),
hc06 (halo ab00040, images `halo:hc06-l1`/`hc06-l2`: real task statement,
`renode/README.md` instead of the RP2040 scripts), yk09 (yubikey 864e5f1, image `yubikey:yk09`: no warning noise, contract
comments, glossary), bms06 (bms a6412e6: native suite 95/95, scenario.yaml, 11 hints,
measurements), qn05 (quakenet bfaa928, image `quakenet:qn05`: reference 6/6 in 182 s),
gt17 (ghosttag 84152f4, image `ghosttag:gt17`), aql10 (aqualine 4f26b51, image
`aqualine:aql10`, 22 checks full and 19 core), bms05 (bms 6622ac7, image `bms:bms05`:
reference 15/15, starter 3/15), sp05 (skypatch 0066845), ps04 (ps 74751ac: validator with 11
of 15 checks), hc05 (halo 7e3dbce), gt16 (ghosttag 105b9f4), yk08 (yubikey ce321a3), qn04,
SkyPatch launcher fix (skypatch e87b6c0), HALO images `hc04-l1`/`hc04-l2`, persona round 8
on `yubikey:yk08` (6/6 passed, mean SUS 72.5; `results/personas/yubikey/README.md`).

## After wave 3, per scenario

- **Renode launch mode (all multi-machine scenarios), first.** `renode --console` with stdin
  held open is small and slow (QuakeNet 453 s, 0.83 GB), with stdin at end of file fast and
  leaking (176 s, 3.03 GB); ledger. Probe on `quakenet:qn05` with the reference: no
  `--console` and the monitor on a port, `--hide-log`/log to file, `--plain`; goal: under
  200 s and under 1.5 GB with the same six check lines. Then apply to SkyPatch
  (`run_gateway.sh` holds stdin open since e87b6c0), PressGuard, VoltChain, HALO, AquaLine.
- YubiKey: yk-09 from round 8 (brief to write): raise the log level of
  `sysbus.flash_controller` in the trusted `.resc`; cut the TODO comments of `persist_state`
  and `restore_state` down to what must hold and move the steps into hints 3 to 6; glossary
  lines for RM0090, YubiKey, HID, compact; worked example before the rules; one sentence on
  non-atomic erase-then-program. Goal check: reference 28/28, starter fails the same 3,
  fewer than 10 warning lines in the log. Then round 9 with the same six.
- GhostTag: persona round 9 on `gt17`.
- AquaLine: persona round 3 on `aql10` (hints `factory/personas/hints/stm32f4-aqualine.md`).
- HALO: write `ide/problem/problem.md` (still the RP2040 placeholder), rebuild the images,
  then persona round 1 on level 1 with the new hints.
- QuakeNet: starter run in the default mode on the final image, measurements, mutation
  matrix, pytest for `trusted/tools/lab_results.py`, then a persona round on `qn05` (use
  `--mem 6Gi` until the launch mode is settled).
- PressGuard: after ps07 and ps08, merge `ps/docs` into `ps/recovered`, check the statement
  against the starter that ps07 built, then `channel-loss` mutant and the full matrix, then
  persona round 1.
- VoltChain: re-run the reference native suite (95 checks) after the
  `derate_discharge_temp_da` extraction, then scenario.yaml, hints, measurements, mutations.
- SkyPatch: measure three stations again with stdin at end of file and 6 GiB before calling
  it a stall (`rv-sp-n3-v120-stdin` was the slow mode: 1083 s wall, all `bytes=0`); the
  polling test station; then the bootloader/app/raider/power-cut driver that emits the
  validator's log lines.

Persona history rebuilt from the cluster: `results/personas/RECOVERED-ROUNDS.md` (AquaLine
had two rounds before the wipe, so its next round is round 3).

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

## Backlog (after the next wave)

1. Reconstruct the 12-15/12-16 goal-check ledger rows from `/srv/lab/runs` (`g<epoch>-*`);
   persona runs are done (`RECOVERED-ROUNDS.md`).
2. Promote each `*/recovered` branch to its canonical name once its goal checks pass (owner
   agreed, 2026-12-23). Main stays a barebones blueprint.
3. Scenarios not started: VanGate (CAN gateway) and UnderDeck (quad) from their spikes, then
   specs for the `idea` rows of the roadmap.
4. Persona harness: the message for a platform failure should say "your code was not built
   or run".
5. Starter-based deletion mutants on every scenario with a starter (delete the lock, the
   check, the retry and see what still passes): HALO level 1 gave 11 of 11 with `info_lock`
   deleted (ledger, 2026-12-23). GhostTag, YubiKey, QuakeNet, AquaLine, VoltChain, then
   PressGuard.
6. labkit 1.1.0 has the starter baseline (`results.baseline(ids)`, `task` in results.json,
   "Your task: K of M checks beyond the starter" in the report; 30 tests). Not in any image
   yet: rebuild the base image (`lab build factory --dockerfile base/Dockerfile --image
   renode-lab/base:zephyr4.4.1-renode1.16.1`) when no worker is building, because it
   invalidates every scenario's build cache once; then each scenario's next task adds
   `baseline:` to `scenario.yaml` and the one call (the untouched starter scores 90 % on
   YubiKey, 73 % on AquaLine, 65 % on HALO level 1; table in the ledger, 2026-12-23).

## Waiting on the owner

- Token: next mint before 2026-12-24 11:04 (owner: will do, it is part of the design).
- cloud_s1 desktop updater (gnome-software, packagekitd): disable it? packagekitd needs root.
- PR #3 (removes `.git-credentials` from `master-restructure`): needs one approving review and
  the branch is locked (`lock_branch`), both the owner's; not overridden with admin rights.
  Rotation of that Gitea login is the owner's. Decided (owner: "you decide"): no history purge;
  a rotated login makes the old one worthless and a purge would break every clone.
- The two pending packages on relay (sudo).
- **Engine capacity: asked at 18:55 and 19:14 whether two requests at a time is intended and
  whether it can be raised.**
- **CPU governor on k8s-master, k8s-worker1, k8s-worker2: owner said yes (15:26); the sudo
  password card timed out twice (15:42, 16:44); open it again when the owner says they are at
  the keyboard.** Needs root on
  each node: `echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`
  (until reboot; a systemd unit or `cpupower` service to keep it). Cost: the nodes idle a few
  watts higher. Gain: scenario runs 2 to 3 times faster when the cluster is quiet, and
  repeatable timings for the thesis.

## Owner decisions (2026-12-23)

- 15:26: CPU governor `performance` on the three nodes: yes. Token mint: the owner does it.
  cloud_s1 updater, PR #3, Actions: "you decide". Decided: GitHub Actions disabled for the
  repository (15:42, `gh api -X PUT .../actions/permissions -F enabled=false`; undo with
  `enabled=true`); the updater is disabled together with the governor change.

- Workers: FEP by default; the metered official DeepSeek provider only as a fallback and
  then at most 2 workers at a time.
- `*/recovered` branches may become the canonical scenario branches. The main branch must
  stay a barebones setup that is the blueprint for new scenarios.
- `.git-credentials` (a Gitea login, in a public GitHub repository): removed from the tips of
  ps, quakenet, skypatch (aqualine, halo, ghosttag, yubikey never carried it after recovery;
  bms after its assessment ends); PR #3 removes it from `master-restructure`. Rotation and
  any history purge are the owner's.
