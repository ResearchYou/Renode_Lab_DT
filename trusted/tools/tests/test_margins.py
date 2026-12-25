"""margins.py: the worst draw of each limit, and docs/margins.json as the gate reads it."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "trusted/tools"))
import margins  # noqa: E402


def test_the_worst_draw_wins() -> None:
    row = ("thermal", "hottest true module", "degC", "max", 60.0)
    [out] = margins.worst_of([(1, "seed 1", [(*row, 52.0, 10)]), (1, "seed 2", [(*row, 54.0, 10)]), (1, "seed 3", [(*row, 53.0, 10)])], "x")
    assert (out["worst"], out["worst_draw"], out["draws"], out["margin"], out["scale"]) == (54.0, "seed 2", 3, 0.6, 10)


def test_a_lower_limit() -> None:
    assert margins.margin("min", 0.5, 3.0, 0) == 5.0 and margins.margin("min", 2.85, 3.3, 1.35) == 0.333


def test_every_check_has_a_row_and_the_reference_keeps_a_quarter_in_the_twin(tmp_path: Path) -> None:
    if shutil.which("cc") is None:
        pytest.skip("no C compiler on this host")
    subprocess.run(["sh", REPO / "trusted/tools/host_twin/twin.sh", REPO / "reference/firmware", "", tmp_path],
                   env={"PATH": __import__("os").environ["PATH"], "TWIN_SEED": "9"}, check=True, capture_output=True)
    out = margins.worst_of([(1, "seed 9", margins.rows(tmp_path, 200.0))], "twin")
    ids = {"run-completes", *(name for name, _f in margins.c.CHECKS + margins.c.PHYSICS_CHECKS)}
    assert {row["check"] for row in out} | set(margins.NOT_NUMERIC) == ids
    assert [row for row in out if row["margin"] < 0.25] == []
    # the same from a run folder as the entrypoint leaves it (run_bms.sh writes renode.json)
    run = tmp_path / "run"
    run.mkdir()
    (run / "logs").symlink_to(tmp_path)
    (run / "results.json").write_text('{"passed": true, "run": {"seed": 9}}')
    (run / "renode.json").write_text('{"cpu_seconds": 200.0}')
    done = subprocess.run([sys.executable, REPO / "trusted/tools/tests/write_margins.py", "--image", "bms:t", "--commit", "c", f"1={run}"],
                          capture_output=True, text=True, check=True)
    assert [row["worst"] for row in json.loads(done.stdout)["margins"]] == [row["worst"] for row in out]


def test_the_file_agrees_with_itself() -> None:
    path = REPO / "docs/margins.json"
    if not path.is_file():
        pytest.skip("not measured yet")
    doc = json.loads(path.read_text())
    for row in doc["margins"]:
        assert row["margin"] == margins.margin(row["sense"], row["limit"], row["worst"], row.get("scale", 0)) >= 0.25, row
