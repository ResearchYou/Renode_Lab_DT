# Working on the lab factory (read this before your task)

You are one worker with one task in one git worktree. A reviewer checks your result against
the task's goal check; anything you report must be reproducible from a run id.

## Where things are

- Your worktree: named in the task (for example `~/lab-wt/aqualine`). Work only there.
- Factory hub (read-only for you unless the task says otherwise): `~/Renode_Lab_DT-factory`.
  - `factory/SCENARIO_CONTRACT.md`: what "done" means for a scenario.
  - `factory/plans/<scenario>/SPEC.md`: the design of each scenario.
  - `factory/results/LEDGER.md`: measurements and what earlier workers got wrong.
  - `factory/kit/README.md`: `labkit`, the results and report library validators use.
- Nothing heavy runs on this machine: no docker, no Renode, no west, no arm-none-eabi-gcc
  here. Every build and test is a cluster run through `lab` (on PATH).

## `lab`

```bash
# Run a command in an image, with a directory uploaded into the container:
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware DIR --firmware-path /work \
    --id <tag>-<what> --out ~/lab-runs/<tag>/<what> --cmd 'cd /work && <command>'
# Run a scenario image the way the platform does (its entrypoint builds /workspace/firmware,
# runs Renode, validates); --firmware replaces the participant firmware:
lab run --image renode-lab/aqualine:aql09b --firmware reference/firmware --id <tag>-ref --out ~/lab-runs/<tag>/ref \
    --collect /workspace/output
# Build an image from a source tree (BuildKit on the cluster):
lab build . --image renode-lab/<scenario>:<tag>
```

- Nothing but `log.txt` and `metrics.json` comes back unless you pass `--collect PATH`
  (`--collect /workspace/output` for a scenario image: that is where results.json and
  report.html are).
- Defaults: 4 CPU, 4 GiB, 1800 s timeout; `--cpu`, `--mem`, `--timeout`, `--env K=V`,
  `--collect /path` change them. The run directory (`log.txt`, `metrics.json`, `output/`)
  is copied to `--out`; the exit code is the run's.
- The namespace has 16 CPUs for everybody. Ask for `--cpu 2` unless the scenario is known to
  need more, and keep to the number of parallel runs your brief gives. A run waits up to an
  hour for room; `--timeout` only counts once it is created. `status: error:quota` (exit
  code 2), or `status: timeout` with `container_started: null`, means the run never started:
  repeat it, it is not a result.
  Memory fills first: the two worker nodes share 22 GiB by request, and five runs at
  `--mem 4Gi` shut everybody else out. (The control-plane node could give another 6 GiB;
  the code is in `lab-remote` but off, see the comment at `SPILL_NODE`.) The default is now
  `--cpu 2 --mem 3Gi`. Read
  `memory_peak_bytes` in the first run's `metrics.json` and ask for that peak plus about
  1 GiB from then on (most scenarios peak between 1.6 and 2.6 GiB; PressGuard 3.0, a HALO
  matrix pod 3.6 to 3.9), never 4Gi by habit.
  Runs of persona sessions (ids `p-...`) go first: while one waits for room your run waits too,
  also when the free room would fit it. The message names the run that is ahead.
- An upload must stay under about 700 KB packed. `build/`, `.git`, `output/` and `lab-runs/`
  are left out.
- Images: `renode-lab/base:zephyr4.4.1-renode1.16.1` (Zephyr 4.4.1 SDK, Renode 1.16.1, gcc,
  python3 with pytest, labkit in `/opt/labkit`) and `renode-lab/pytest:py3.12` (python only,
  starts in 2 s). Pods have no internet.
- Run ids start with your task tag. Give every run its own id.
- At most 5 runs at a time across everyone, so do not start more than 2 at once.

## Many rows: use `lab batch`

A matrix, a sweep of seeds or a set of reference draws goes into one pod, not one pod per row
(a pod waits 10 to 60 minutes for room) and not into a script of your own:

```bash
export PYTHONPATH=~/Renode_Lab_DT-factory/factory/kit
python3 -m labkit.matrix prepare --reference reference/firmware --patches trusted/mutations \
    --tree starter=firmware --setting p0:AQL_PHASE_MS=0 --setting p131:AQL_PHASE_MS=131 --out PACK
lab batch --image renode-lab/aqualine:aql15 --rows PACK/ROWS.tsv --pack PACK \
    --id <tag>-matrix --out ~/lab-runs/<tag>/matrix
python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED ~/lab-runs/<tag>/matrix
```

- `ROWS.tsv` has one row per line, `label<TAB>tree<TAB>K=V K=V ...`; write it by hand for a
  sweep. `lab --help` has the format. Every row gets a fresh tree and the image's entrypoint.
- `--out/table.tsv` has label, exit code, verdict, failed check ids, seconds and peak MiB.
  Verdicts other than `pass` and `fail` (`void`, `crash`, `timeout`, `inconsistent`,
  `not-run`) judge nothing: repeat those rows.
- `--row-timeout` (900 s) limits a row, `--timeout` all rows of a pod. Exit code 0 means every
  row ran, whatever its verdict; 4 means some did not.
- Do not pin a batch with `--node` on a full cluster: the pod then waits for that node after
  its clock has started, and the clock runs out before the rows do (`t1-batch-aql15b`: 47 of
  its 50 minutes).
- `--parallel N` deals the rows to N pods. It counts as N runs; keep it at 1 unless your brief
  gives you more. Results come back when the pod ends: split a matrix of several hours.
- EXPECTED and the classes: `factory/kit/README.md`.

## Rules

1. Do the task you were given, then stop and report. If the stop condition in the task
   happens, stop and report what you found. Do not start a neighbouring task.
2. Never patch Zephyr, Renode or other upstream code to get past a problem. Report it.
3. No scratch-script loops. If you need an analysis, write one script in the tree, run it,
   keep it or delete it.
4. Do not weaken a test or a check to make it pass. A test you believe is wrong goes in the
   report with the reason.
5. Every number or fact you write into a document comes from a run you made; name the run id.
   Do not write a measurement you did not take.
6. Trusted firmware never spins (`k_busy_wait`, polling the clock): it costs about 25 wall
   seconds per virtual second per machine in Renode. Multi-machine trusted firmware uses
   `CONFIG_TICKLESS_KERNEL=n` and `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`.
7. `emulation RunFor` takes `hh:mm:ss.ffffff`; a bare number is seconds.
8. You do not commit. Never run `git commit`, `git push`, `git checkout`, `git switch`,
   `git reset`, `git stash`, `git clean`, `git rebase` or `git merge` (`git status` and
   `git diff` are fine). Leave your changes in the working tree of your worktree and list
   every changed and new file in your report: the reviewer reads the whole diff, reruns the
   tests and commits with their own message. Do not touch other worktrees, and never write
   `.git-credentials`, tokens or keys other than the lab's own test keys into a file.
   (The owner's rulebook: `~/deepseek-workhorse/04-reviewing.md`, "Commit discipline", and
   `templates/CODING_MO.md` section 6. Commits credit the human author only: no co-author
   trailer for a model, no "generated with" line.)
9. If the same failure survives three attempts, stop and report it with the three run ids.
10. The cluster is reached through `lab build` and `lab run` only. Never ssh to a cluster
    node, never call `kubectl`, `docker`, `crictl` or `ctr`, never create Kubernetes objects,
    never add a setuid program or a privileged step to an image. If a run seems to use an old
    image, build under a new tag and compare the `image_id` in `metrics.json` with the digest
    `lab build` printed. A problem of the platform is reported, not repaired.
11. Scenario images run as root with root-owned trusted trees that have no group or other
    write bit. No `USER` line: the runner's firmware upload unpacks as the image's user.
12. Never hide a file from git (`skip-worktree`, `assume-unchanged`, `.git/info/exclude`).
    If the goal check forbids a path your task needs, stop and report.
13. Waiting is done inside a command. A message without a tool call ends your turn, and a
    worker whose turn has ended does nothing more: "waiting for the batch" as a message is
    the end of your work, not a wait. To wait for a run, block on it:
    `until grep -q "end l1" run.log; do sleep 60; done` with the longest timeout you have,
    and issue it again if it times out. `lab` itself waits for room in the quota (persona
    runs go first; an hour is normal on a full day). Your last message is the report.

## Report

End with a report file at the path the task gives, and repeat its summary as your final
message:

```
RESULT: done | partial | blocked
GOAL CHECK: <command and run id> -> <pass/fail and the line that shows it>
WHAT CHANGED: <files, commits>
RUNS: <run id: what it showed> ...
OPEN: <what is not done, what the reviewer should look at>
```
