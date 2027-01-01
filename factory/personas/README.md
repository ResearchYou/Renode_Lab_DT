# Persona sessions

A persona session is a usability test of one lab scenario: a DeepSeek agent plays one
realistic participant from `library/` and works on the scenario the way a student does in
the IDE: edit firmware, press Run, read the report, take hints. The rules the agent follows
are in [PERSONA_MO.md](PERSONA_MO.md).

## Run one

```bash
# 1. The participant surface (firmware, problem statement, renode notes) from the image:
python3 factory/personas/session.py extract \
  --image challenge-platform/digital-twin:nrf52840-swarm-ghosttag-apocalypse --out ~/lab-sessions/surfaces/ghosttag
# 2. A session (stops on pass, give-up, out of runs, blocks, or the overrun limit). The scenario sets the length
#    (GhostTag is an 8-hour hackathon) and the native check a participant runs in the IDE terminal:
#    use the image's own check script, never a hand-written compile line: the script also runs the
#    object inspection of the graded build, and a persona must see what a participant sees.
python3 factory/personas/session.py start --persona factory/personas/library/ioana-popescu.yaml \
  --image challenge-platform/digital-twin:nrf52840-swarm-ghosttag-apocalypse \
  --surface ~/lab-sessions/surfaces/ghosttag \
  --hints factory/personas/hints/nrf52840-swarm-ghosttag-apocalypse.md \
  --env TAG_COUNT=6 --env SIMULATION_SECONDS=8 \
  --session-minutes 480 --block-minutes 40 --max-blocks 0 --overrun-factor 2.0 \
  --check-cmd '/workspace/scripts/check.sh /workspace/firmware' \
  --sessions-root ~/lab-sessions --results-dir factory/results/personas/ghosttag
```

## Before a round: the preflight

`session.py start` first runs [preflight.py](preflight.py) and stops with exit code 2, one sentence per reason, before any
model call and before it creates a session. Ask it alone with

```bash
~/lab-sessions/venv/bin/python -m factory.personas.preflight --image renode-lab/ghosttag:gt20
```

It wants an image tag of record in `results/registry.json` (a candidate is refused until its [promotion](../bin/README.md)), no open gate item among (b) evidence table, (c) mutants,
(i) sandbox and (j) end of the run (the code says why these, and which statuses), and on disk under `~/lab-runs` a
reference run that passed and a starter run that failed as `baseline` declares, both of the newest build (digest) of the
tag. Run directories are recognised by `ref`, `reference` or `starter` in their name, batch rows by their label; a run
counts only if it used the image's own entrypoint. Regenerate the registry (`factory/bin/registry`) first: the
preflight judges the facts in that file. A FAIL of (k) image = commit or (l) runs on this image refuses too; for a
scenario with levels only the level of the asked tag counts.

`--pilot "reason"` runs a round that the preflight refuses. The reason and what was refused go into every
`summary.json` and above the round's numbers in the round table: a pilot is not a result. A dry run is not checked.

## Pace and budget

Persona files give their typing pace per 20 minutes; longer blocks scale it. Each block has a hard
allowance of twice the block's pace typed lines (new or rewritten; deleting and moving code is
free). `typing-left` on the persona's PATH prints the typed lines so far, the allowance and the
minutes the block will cost as it stands; `run-twin`
and `check` print the same line and refuse to start while the block is over the allowance. A block
still over the allowance at its end is rejected: the firmware is restored to the block-start
snapshot, the rejected tree is kept in `private/blocks/bNN/rejected/`, the block is charged its
planned length and recorded with `rejected: true`, `lines_changed` and `allowance`, and the journal
is kept. The clock charges a block its length or its typing time, whichever is longer. A session does not stop when
`minutes_used` reaches the planned `--session-minutes` budget: it continues, and is told in the
brief and at every block start how far past the plan it is, until it passes, reaches
`--overrun-factor` times the budget (default 2.0; 1.0 is the old stop-at-budget behavior) and
ends `out_of_overrun`, or stops for another reason. The block ceiling grows with the factor
unless `--max-blocks` is given. `run-twin` is refused for time only when this block's typing
alone (pro rata) would pass the hard overrun limit. When an overrun session about to end for
time has changed firmware since its last twin run, the harness runs it once more itself
(`final_auto: true`, not counted against the persona's runs).

Keep `--sessions-root` outside every git repository: the agent's file tools are limited to
its workspace, and opencode widens the project to an enclosing repository.

Launch rounds detached (`setsid nohup bash -c "..." &`), one log per session: a session takes
hours and a shell with a time limit kills it. A killed session continues with

```bash
python factory/personas/session.py resume --session ~/lab-sessions/<session>
```

The cut block is charged for what it typed and ran (marked `interrupted` in the summary), the
persona is told about the outage, and the next block goes on in the same agent conversation.
Sessions started before 2026-12-23 18:30 have no `private/plan.json` and cannot be resumed.

A block in which the model never answered (launcher error, no tokens, nothing typed or run) is an
outage: it costs no minutes, does not count against the block ceiling and is marked `outage`. The
driver waits 1, 2, 4, 10, 10 and 10 minutes before new tries (longer than the engine's daily
restart) and only then ends the session with `launcher_error`. Such a session goes on with
`session.py resume --reopen --session <dir>`: its old summary, state and feedback blocks move to
`private/reopened/<n>/`, silent blocks are refunded, and the new summary lists `reopened`.

## What runs where

- [session.py](session.py) builds `<session>/workspace` (the agent's whole world) and
  `<session>/private` (state, brief, config, block snapshots, runs), then calls
  [run-block.sh](run-block.sh) (through [sandbox-launcher.sh](sandbox-launcher.sh), bubblewrap) once per block with `WORKHORSE_CFG` set to the session's
  locked-down opencode config (shell: only `run-twin`, `hint` and `check`, alone; no Code Mode or
  automations, no web, no subagents, no files outside the workspace). The config keeps the `{env:FEP_OWNER_TOKEN}` reference; the
  launcher reads the owner token itself.
- [twin.py](twin.py) is behind `run-twin`, `hint` and `check` (wrappers in `private/bin`, on PATH).
  A run is a cluster job (`factory/bin/lab run`) with the scenario image; the agent sees the
  log without lab markers (whole up to 300 lines, else the first 60 and last 200; every log is
  saved whole in the workspace as `logs/run-NN.log` or `logs/check-NN.log`), the check list
  and the run's whole `output/`, subdirectories included (`report.html`, `run1/*.log` ...; files over 8 MB
  are named in `output/LEFT_OUT.txt`; until 31 December only the files of the top directory were copied).
  Platform failures are
  refunded. From the second run on, `lab run --previous` takes along the session's last judged results (cut to what the
  kit compares, `private/runs/rNN/previous-results.json`), read from the harness's archive and never from the
  workspace; the report then says what changed. If the runner refuses the file, the run is tried again without it.
  A void run (exit code 3 or `"void": true`) costs no run. The harness counts void attempts per binary
  (`firmware.sha256` in the results, else the source tree) in `private/state.json`: after three it stops retrying and
  refuses that firmware until it changes. A run the firmware itself ended (`run-completes` failed) counts as failed. `run-twin --last` says when the firmware changed since that run. `hint N` takes a
  hint by topic (titles from `## Hint N: title` headings, listed in the brief); repeating a
  taken hint is free. `check` runs `--check-cmd` in the scenario image (1 CPU, ~5 s), costs no
  run and no minutes, and is capped per block (`--max-block-checks`, default 6).
- [feedback.py](feedback.py) is the form a persona fills in at the end. Since 31 December remarks about our own rules (clock,
  blocks, typing pace, number of runs) have a field of their own, `session_rules`: until then they were the `worst_moment` of 213
  of 666 sessions, one in three, and the lab's worst moment went unsaid. The rules and the ratings are unchanged.
- [feedback.py](feedback.py) holds the feedback form (ratings, the 10 SUS statements, NPS,
  stuck points, mode-specific findings or review) and its validation.

## Results

`<results-dir>/<session-id>/` gets `summary.json`, `journal.md`, `feedback.json` and
`rNN.txt` (exactly what the agent saw for each run). `summary.json`
(`persona.summary/1`) has the end reason (`passed`, `gave_up`, `out_of_runs`,
`out_of_time`, `out_of_overrun`, `launcher_error`), per-block typed lines and the minutes
they cost, runs with check progress, timings, `minute` (charged minutes when the run started),
`queue_seconds` (wall time minus the command's own seconds, not charged to the persona),
`final_auto` on the harness's last automatic run, hints with their block, tokens, wall time,
the parsed feedback and the SUS score. The summary adds `minutes_budget`,
`minutes_at_pass` (charged minutes at the start of the passing run, `null` if never passed),
`passed_in_budget` (true only when that minute is at or before the budget), `overrun_minutes`,
`blocks_rejected`, `queue_seconds_total`, `void_runs`, `preflight` (the whole record, with the gate's item
states), `pilot` (the reason or `null`) and `image_digests` (the builds the runs used). Old summaries without these fields still load in
[round_table.py](round_table.py); rejected blocks print in "Lines per block" with `!`, explained
in a footnote under the table.

Report a round from the table:

```bash
python factory/personas/round_table.py factory/results/personas/<scenario> --tag <image tag>
```

After each round also `python factory/personas/near_miss.py --only`: runs in which one check alone failed, by less than 2 %
of its limit. Each is either a true miss or a check that is stricter than its statement (two of those on 1 January 2027).

It prints one row per session (persona, end reason, passed in budget, minutes at pass, checks
per run, lines per block, hints, SUS, typed lines, first-run pass, void runs, image digest, gate, pilot), the red team in
a table of its own, warnings (a pilot; a level everybody passed at the first run; a red-team pass) and each session's progress curve as `minute:checks`
pairs. State pass in budget and pass at all separately, and give the median minutes at pass
per persona kind (expert/novice) next to the counts; do not report a single pass count that
hides passes after the planned budget.

## After a round: is the host suite right?

A red host suite ends a judged run before the simulation, so a wrong case looks like a student's mistake. Fly the
firmwares that only the host suite stopped past it, on the image of record:

```bash
factory/bin/replay_rejected.py pack OUT --scenario <name>     # one tree per different firmware, two seeds
lab batch --image renode-lab/<image>:<tag> --rows OUT/<tag>/ROWS.tsv --pack OUT/<tag> --id <id> --out OUT/<tag>/runs
factory/bin/replay_rejected.py report OUT
```

A SUSPECT is a firmware to which only the host suite objects, on every seed. Either the case is wrong, or the twin
has no check for what it found; read the case before the round's numbers are used.

## Before a round: the statement jury

[JURY.md](JURY.md): the same personas answer closed questions about the statement, without a cluster run;
where they split, the statement is ambiguous.

## Tests

```bash
~/lab-sessions/venv/bin/python -m pytest -q factory/personas
```
The tests use a fake `lab` and a scripted fake launcher; they never call a model or the cluster.
