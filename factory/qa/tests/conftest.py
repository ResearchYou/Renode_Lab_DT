"""A scenario in miniature: a validator over one log, and a run directory that passes it."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters import Adapter  # noqa: E402

# `rate` wants 9 beats but does not look where they are; nothing reads `noise` or the MARK line.
VALIDATOR = '''
import json, re, sys
from pathlib import Path
text = (Path(sys.argv[1]) / "bus.log").read_text()
if "BOOM" in text:
    raise SystemExit("boom at line 7")
beats = re.findall(r"^BEAT t=(\\d+) value=(\\d+)", text, re.M)
checks = {"rate": len(beats) >= 9, "value": len({v for _, v in beats}) > 1}
if not text:
    Path(sys.argv[2], "results.json").write_text(json.dumps(
        {"checks": [{"id": c, "passed": False} for c in checks]}))
    raise SystemExit(1)
for name, ok in checks.items():
    print(f"{name}: {'PASS' if ok else 'FAIL'} beats={len(beats)}")
'''


@pytest.fixture
def adapter() -> Adapter:
    return Adapter("mini", ("{tree}/check.py", "{logs}", "{out}"), ("bus.log", "console.log"),
                   participant_files=("console.log",), kinds=((r"^BEAT ", "BEAT"),), caused=r"^(BEAT|MARK)")


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    path = tmp_path / "tree"
    path.mkdir()
    (path / "check.py").write_text(VALIDATOR)
    return path


@pytest.fixture
def make_run(tmp_path: Path):
    def make(name: str, beats: int = 10, stored: dict[str, bool] | None = None, extra: str = "") -> Path:
        run = tmp_path / "runs" / name
        logs = run / "output/output/logs"
        logs.mkdir(parents=True)
        (logs / "bus.log").write_text(extra + "".join(
            f"BEAT t={i * 1000000} value={i} noise={i * 3}\nMARK t={i * 1000000 + 5}\n" for i in range(beats)))
        (logs / "console.log").write_text("hello\n")
        (run / "metrics.json").write_text(json.dumps({"image": "reg:5000/lab/mini:v1"}))
        if stored is not None:
            (run / "output/output/results.json").write_text(json.dumps(
                {"checks": [{"id": c, "passed": p} for c, p in stored.items()]}))
        return run
    return make
