from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PERSONAS_DIR = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent

for path in (PERSONAS_DIR, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import pytest  # noqa: E402
import yaml  # noqa: E402

from helpers import (  # noqa: E402
    FAKE_LAUNCHER, FAKE_PERSONA, HINTS, PASSING_LAB, json_text, make_state, write_script, wrapper,
)


@pytest.fixture(autouse=True)
def fake_lab(tmp_path: Path, monkeypatch) -> None:
    """Every test gets a fake lab at <tmp_path>/lab; the fake launchers point the state at it."""
    write_script(tmp_path / "lab", PASSING_LAB)
    monkeypatch.setenv("FAKE_LAB", str(tmp_path / "lab"))


@pytest.fixture
def lab(tmp_path: Path) -> Path:
    """The fake lab that writes a log, metrics and a report into --out."""
    return tmp_path / "lab"


@pytest.fixture
def session(tmp_path: Path, lab: Path) -> Path:
    """A private session dir with a workspace, a firmware dir and both wrappers."""
    private = tmp_path / "session" / "private"
    workspace = private.parent / "workspace"
    (workspace / "firmware").mkdir(parents=True)
    (workspace / "firmware" / "main.c").write_text("int main(void) { return 0; }\n")
    (workspace / "journal.md").write_text("# Journal\n\n")
    private.mkdir()
    (private / "state.json").write_text(json_text(make_state(workspace, lab)))
    (private / "hints.json").write_text(json_text(HINTS))
    (private / "bin").mkdir()
    wrapper(private / "bin" / "run-twin", "run", private)
    wrapper(private / "bin" / "hint", "hint", private)
    return private


@pytest.fixture
def persona_dir(tmp_path: Path) -> Path:
    """A small valid persona file."""
    path = tmp_path / "persona.yaml"
    path.write_text(yaml.safe_dump(FAKE_PERSONA), encoding="utf-8")
    return path


@pytest.fixture
def surface(tmp_path: Path) -> Path:
    root = tmp_path / "surface"
    for name in ("firmware", "problem", "renode"):
        (root / name).mkdir(parents=True)
    (root / "firmware" / "main.c").write_text("int main(void) { return 0; }\n")
    (root / "problem" / "problem.md").write_text("# Task\n")
    (root / "renode" / "README.md").write_text("# Hardware\n")
    return root


@pytest.fixture
def base_config(tmp_path: Path) -> Path:
    path = tmp_path / "opencode.json"
    provider = {"options": {"baseURL": "http://127.0.0.1:1/v1", "apiKey": "{env:FEP_OWNER_TOKEN}"},
                "models": {"model-a": {"name": "A", "options": {"reasoningEffort": "high"}}}}
    config = {"provider": {"fep": provider}, "providers": {"fep": provider},
              "permission": {"bash": {"*": "allow", "git commit*": "deny"}, "edit": "allow"}}
    path.write_text(json_text(config), encoding="utf-8")
    return path


@pytest.fixture
def launcher(tmp_path: Path) -> Path:
    return write_script(tmp_path / "launcher", FAKE_LAUNCHER)



SESSION = Path(__file__).resolve().parents[1] / "session.py"
SCRIPTED_LAUNCHER = Path(__file__).resolve().parent / "scripted_launcher.py"


@pytest.fixture
def agent(tmp_path: Path, persona_dir: Path, surface: Path, base_config: Path):
    """A start command wired to a scripted fake agent and the fake lab."""
    hints = tmp_path / "hints.md"
    hints.write_text("# Hints\n\n## Hint 1\nfirst\n\n## Hint 2\nsecond\n", encoding="utf-8")

    def run(steps: list[dict], *extra: str, env: dict[str, str] | None = None,
            pilot: str | None = "harness test") -> subprocess.CompletedProcess:
        events = tmp_path / "events"
        events.mkdir(exist_ok=True)
        script = tmp_path / "script.json"
        script.write_text(json.dumps({"steps": steps, "events": str(events)}))
        environment = {"PATH": "/usr/local/bin:/usr/bin:/bin", "FAKE_EVENTS_DIR": str(events),
                       "FAKE_SCRIPT": str(script), "LAB": str(tmp_path / "lab"),
                       "PERSONA_OUTAGE_WAITS": "0 0 0"}
        environment.update(env or {})
        command = [
            sys.executable, str(SESSION), "start", "--persona", str(tmp_path / "persona.yaml"),
            "--image", "example/fake-scenario:scenario", "--surface", str(tmp_path / "surface"),
            "--hints", str(hints), "--sessions-root", str(tmp_path / "sessions"),
            "--results-dir", str(tmp_path / "results"), "--base-config", str(tmp_path / "opencode.json"),
            "--launcher", str(SCRIPTED_LAUNCHER), "--runs-dir", str(events), "--lab", str(tmp_path / "lab"),
            "--max-blocks", "6", "--registry", str(tmp_path / "registry.json"), "--lab-runs", str(tmp_path / "lab-runs"),
            *(["--pilot", pilot] if pilot is not None else []), *extra,
        ]
        return subprocess.run(command, capture_output=True, text=True, timeout=300, env=environment)

    def resume(session_dir: Path, *extra: str) -> subprocess.CompletedProcess:
        """Continue a session of this fixture; the script's call counter carries on."""
        events = tmp_path / "events"
        environment = {"PATH": "/usr/local/bin:/usr/bin:/bin", "FAKE_EVENTS_DIR": str(events),
                       "FAKE_SCRIPT": str(tmp_path / "script.json"), "LAB": str(tmp_path / "lab"),
                       "PERSONA_OUTAGE_WAITS": "0 0 0"}
        command = [sys.executable, str(SESSION), "resume", "--session", str(session_dir), *extra]
        return subprocess.run(command, capture_output=True, text=True, timeout=300, env=environment)

    run.resume = resume
    return run

@pytest.fixture
def feedback_file(tmp_path: Path) -> Path:
    """A complete, valid feedback.json."""
    doc = {
        "persona_id": "test-persona", "finished": True, "minutes_spent": 30,
        "ratings": {"task_clarity": 4, "difficulty": 3, "fun": 4, "learning": 5,
                    "report_usefulness": 3, "error_messages": 2, "realism": 4, "hints_quality": 4},
        "sus": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2], "nps": 7,
        "stuck_points": [{"what": "crc", "minutes": 10, "resolved_by": "hint 1"}],
        "confusing_terms": ["epoch"], "best_moment": "first pass", "worst_moment": "replay test",
        "suggestions": ["more examples"], "quote": "Tough but fair.",
    }
    path = tmp_path / "valid-feedback.json"
    path.write_text(json_text(doc), encoding="utf-8")
    return path