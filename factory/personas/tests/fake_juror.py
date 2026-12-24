#!/usr/bin/env python3
"""Fake launcher for the jury tests: a deterministic juror behind the real launcher protocol.

It is called as ``NAME MESSAGE_FILE`` and leaves opencode-like events in
$PERSONA_RUNS_DIR/NAME.jsonl. $FAKE_JURY names a JSON file::

    {"default": {question id: [answer text, confidence, quote]}, "<persona id>": {...},
     "mode": {"<persona id>": "fail" | "prose" | "edit"}, "reply": text}

A juror finds the letter of its answer in the message itself, so a question the message does not
carry cannot be answered.
"""
import json
import os
import re
import sys
from pathlib import Path

name, message = sys.argv[1], Path(sys.argv[2]).read_text()
plan = json.loads(Path(os.environ["FAKE_JURY"]).read_text())
persona = name.split("--")[1]
mode = plan.get("mode", {}).get(persona)
config = json.loads((Path(os.environ["WORKHORSE_CFG"]) / "opencode" / "opencode.json").read_text())
assert set(config["permission"].values()) == {"deny"}

answers = []
wanted = {**plan["default"], **plan.get(persona, {})}
for block in re.findall(r"^### (\S+)\n(.*?)(?=\n\n)", message, re.DOTALL | re.MULTILINE):
    answer, confidence, quote = wanted[block[0]]
    letters = {text: letter for letter, text in re.findall(r"^([A-F])\) (.*)$", block[1], re.MULTILINE)}
    answers.append({"id": block[0], "answer": letters.get(answer, answer), "confidence": confidence, "quote": quote})

text = plan.get("reply") or "Here you are:\n```json\n" + json.dumps({"answers": answers}, indent=1) + "\n```"
if mode == "prose":
    text = "I would rather not."
if mode == "edit":
    (Path(os.environ["WORKHORSE_WT"]) / "notes.md").write_text("x")
events = [{"type": "step_finish", "sessionID": "ses_x",
           "part": {"tokens": {"input": 1000, "output": 50, "reasoning": 5}}},
          {"type": "text", "sessionID": "ses_x", "part": {"type": "text", "text": text}}]
with (Path(os.environ["PERSONA_RUNS_DIR"]) / f"{name}.jsonl").open("w") as handle:
    handle.writelines(json.dumps(event) + "\n" for event in events)
sys.exit(1 if mode == "fail" else 0)
