"""Shared constants and builders for the persona tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PERSONAS_DIR = Path(__file__).resolve().parents[1]
TWIN = PERSONAS_DIR / "twin.py"
IMAGE = "challenge-platform/digital-twin:fake-scenario"
HINTS = ["first hint", "second hint", "third hint"]

PASSING_LAB = '''#!/usr/bin/env python3
import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
sleep_s = float(os.environ.get("FAKE_SLEEP", "0"))
if sleep_s:
    time.sleep(sleep_s)
out = Path(args[args.index("--out") + 1])
out.mkdir(parents=True, exist_ok=True)
(out / "args.json").write_text(json.dumps(args))
long_lines = "".join(f"line {i}\\n" for i in range(1, int(os.environ.get("FAKE_LONG_LOG", "0")) + 1))
(out / "log.txt").write_text("@@LAB_START@@\\nbuild ok\\n" + long_lines + "[PASS] frame crc\\n"
                             "[FAIL] replay refused: got accept\\n@@LAB_METRICS@@ {}\\n")
if os.environ.get("FAKE_INFRA") == "1":
    sys.exit(1)
once = out / "infra-once"
if os.environ.get("FAKE_INFRA_ONCE") == "1" and not once.exists():
    once.write_text("failed once")
    sys.exit(143)
(out / "output" / "output").mkdir(parents=True, exist_ok=True)
(out / "output" / "output" / "report.html").write_text("<html>report</html>")
void_mode = os.environ.get("FAKE_VOID", "")
void_once = out / "void-once"
is_void = void_mode == "1" or (void_mode == "once" and not void_once.exists())
if void_mode == "once" and not void_once.exists():
    void_once.write_text("void once")
if is_void:
    (out / "output" / "output" / "results.json").write_text(json.dumps({
        "void": True, "verdict": "void", "passed": False, "run_id": "p-0123abcd-r01",
        "summary": "The platform could not judge this run; it does not count. "
                   "Send this to the instructor: replay differs from the logged TRUTH: "
                   "first differing tick=10 (run id: p-0123abcd-r01).",
        "infrastructure_error": {"text": "replay differs from the logged TRUTH: first differing tick=10",
                                 "t": 0.1, "events": ["n1 TRUTH tick=10"]},
        "checks": [{"title": "thermal", "passed": None, "detail": "infrastructure error: replay differs"}],
    }))
    exit_code = 3
elif os.environ.get("FAKE_RESULTS") == "1":
    (out / "output" / "output" / "results.json").write_text(json.dumps({
        "summary": "2 of 3 checks passed",
        "checks": [
            {"title": "frame crc", "passed": True, "detail": ""},
            {"title": "replay refused", "passed": False, "detail": "got accept", "hint": "check the epoch"},
            {"title": "energy", "passed": False, "detail": "81 units"},
        ]}))
    exit_code = 0 if os.environ.get("FAKE_PASS") == "1" else 1
else:
    exit_code = 0 if os.environ.get("FAKE_PASS") == "1" else 1
(out / "metrics.json").write_text(json.dumps({"status": "completed", "exit_code": exit_code,
    "node": "worker-3", "cmd_seconds": float(os.environ.get("FAKE_CMD_SECONDS", "1.5")),
    "memory_peak_bytes": 2048}))
sys.exit(exit_code)
'''

FAKE_LAUNCHER = (Path(__file__).with_name("scripted_launcher.py")).read_text()
QUEST_LAUNCHER = FAKE_LAUNCHER
QUEST_LAB = PASSING_LAB


FAKE_PERSONA = {
    "id": "test-persona",
    "name": "Test Persona",
    "mode": "solve",
    "knows": {"c": "a little", "embedded": "Arduino"},
    "does_not_know": ["Renode"],
    "habits": ["runs often"],
    "pace": {"lines_per_block": 10},
    "budget": {"minutes": 40, "runs": 6, "hints": 3},
    "reasoning_effort": "low",
}


def write_script(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def wrapper(path: Path, subcommand: str, private: Path) -> Path:
    return write_script(path, f'#!/usr/bin/env bash\nexec python3 "{TWIN}" {subcommand} --session "{private}" "$@"\n')


def make_state(workspace: Path, lab: Path, **overrides: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "schema": "persona.state/1", "image": IMAGE, "env": [], "lab": str(lab),
        "workspace": str(workspace), "run_prefix": "p-0123abcd", "cpu": "4", "mem": "4Gi",
        "timeout": 900, "block": 1, "block_minutes": 20, "block_runs": 0, "max_block_runs": 4,
        "runs_left": 18, "hints_left": 6, "runs": [], "hints": [], "passed": False,
        "minutes_budget": 120, "overrun_factor": 2.0, "minutes_at_pass": None,
        "passed_in_budget": False, "overrun_minutes": 0.0, "end_reason": None,
    }
    state.update(overrides)
    return state


def read_state(private: Path) -> dict[str, Any]:
    return json.loads((private / "state.json").read_text())


def json_text(value: Any) -> str:
    return json.dumps(value)
