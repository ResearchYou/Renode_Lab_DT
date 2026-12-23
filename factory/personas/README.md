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
# 2. A session (stops on pass, give-up, out of runs or time). The scenario sets the length
#    (GhostTag is an 8-hour hackathon) and the native check a participant runs in the IDE terminal:
#    use the image's own check script, never a hand-written compile line: the script also runs the
#    object inspection of the graded build, and a persona must see what a participant sees.
python3 factory/personas/session.py start --persona factory/personas/library/ioana-popescu.yaml \
  --image challenge-platform/digital-twin:nrf52840-swarm-ghosttag-apocalypse \
  --surface ~/lab-sessions/surfaces/ghosttag \
  --hints factory/personas/hints/nrf52840-swarm-ghosttag-apocalypse.md \
  --env TAG_COUNT=6 --env SIMULATION_SECONDS=8 \
  --session-minutes 480 --block-minutes 40 --max-blocks 0 \
  --check-cmd '/workspace/scripts/check.sh /workspace/firmware' \
  --sessions-root ~/lab-sessions --results-dir factory/results/personas/ghosttag
```

Persona files give their typing pace per 20 minutes; longer blocks scale it. The clock charges a
block its length or its typing time, whichever is longer; `run-twin` is refused only when this
block's typing alone (pro rata) has used up the session's remaining minutes.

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
  and `output/report.html`. Platform failures are
  refunded. `run-twin --last` says when the firmware changed since that run. `hint N` takes a
  hint by topic (titles from `## Hint N: title` headings, listed in the brief); repeating a
  taken hint is free. `check` runs `--check-cmd` in the scenario image (1 CPU, ~5 s), costs no
  run and no minutes, and is capped per block (`--max-block-checks`, default 6).
- [feedback.py](feedback.py) holds the feedback form (ratings, the 10 SUS statements, NPS,
  stuck points, mode-specific findings or review) and its validation.

## Results

`<results-dir>/<session-id>/` gets `summary.json`, `journal.md`, `feedback.json` and
`rNN.txt` (exactly what the agent saw for each run). `summary.json`
(`persona.summary/1`) has the end reason, per-block changed lines and the minutes they cost, runs
with check progress and timings, hints with their block, tokens, wall time, the parsed
feedback and the SUS score.

## Tests

```bash
./.lab run --image renode-lab/pytest:py3.12 --firmware factory/personas --firmware-path /work \
  --cpu 2 --mem 2Gi --id persona-tests --cmd 'cd /work && python3 -m pytest -q -p no:cacheprovider tests'
```
The tests use a fake `lab` and a scripted fake launcher; they never call a model or the cluster.
