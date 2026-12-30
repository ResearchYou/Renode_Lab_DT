#!/usr/bin/env python3
"""Fake launcher for the session tests, standing in for run-task-renode.sh.

Every call is one block or one feedback round; call N performs step N of $FAKE_SCRIPT (the
last step repeats). It never touches private/state.json: only run-twin does, as in a real
session. Steps may combine these keys:
{"twin": true, "pass": bool}  run run-twin (from PATH); the fake lab passes when "pass" is true
{"edit": n}                   rewrite firmware/main.c with n lines
{"journal": t}                append text to the journal
{"feedback": path}            copy a feedback file into the workspace
{"text": t}                   final message (default "BLOCK DONE")
{"fail": true}                exit 1 after writing the events
{"silent": true}              exit 1 without an answer, as when the engine is unreachable
{"kill_driver": true}         kill the session driver (the parent) mid-block, as a reboot would
"""
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

name, message_file = sys.argv[1], Path(sys.argv[2])
session = sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else "ses_test"
script = json.loads(Path(os.environ["FAKE_SCRIPT"]).read_text())
events = Path(script["events"])
events.mkdir(parents=True, exist_ok=True)
counter = events / "calls"
call = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(call))
steps = script["steps"] or [{}]
step = steps[min(call, len(steps)) - 1]
workspace = Path(os.environ["WORKHORSE_WT"])
config = json.loads((Path(os.environ["WORKHORSE_CFG"]) / "opencode" / "opencode.json").read_text())
(events / f"{name}.message").write_text(message_file.read_text())
(events / f"{name}.argv").write_text(json.dumps(sys.argv[1:]))
(events / f"{name}.apikey").write_text(config["provider"]["fep"]["options"]["apiKey"])


def emit(kind, part):
    """Same shape as opencode --format json events."""
    with (events / f"{name}.jsonl").open("a") as handle:
        handle.write(json.dumps({"type": kind, "sessionID": session, "part": part}) + "\n")


if step.get("silent"):
    emit("error", {"type": "error"})
    sys.exit(1)
emit("step_finish", {"type": "step-finish", "tokens": {"input": 100, "output": 20, "reasoning": 5}})
if "journal" in step:
    with (workspace / "journal.md").open("a") as handle:
        handle.write(step["journal"] + "\n")
if "edit" in step:
    lines = "".join(f"/* changed */ {i}\n" for i in range(step["edit"]))
    (workspace / "firmware" / "main.c").write_text(lines)
if "feedback" in step:
    (workspace / "feedback.json").write_text(Path(step["feedback"]).read_text())
if step.get("twin"):
    subprocess.run(["run-twin"], capture_output=True, cwd=workspace,
                   env={**os.environ, "FAKE_PASS": "1" if step.get("pass") else "0"})
if step.get("kill_driver"):
    os.kill(os.getppid(), signal.SIGKILL)
    sys.exit(137)
if step.get("fail"):
    sys.exit(1)
emit("text", {"type": "text", "text": step.get("text", "BLOCK DONE")})
sys.exit(0)
