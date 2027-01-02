from __future__ import annotations

import json
import sys
from pathlib import Path

import lab_results
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/renode"))
import margins  # noqa: E402


def run(out: Path, row: str, level: int, value: float, verdict: str = "pass", seed: int = 1) -> None:
    names = {m for lv, _, _, m, _, _ in margins.LIMITS if lv == level and m}
    folder = out / "p1" / row
    folder.mkdir(parents=True)
    (folder / "results.json").write_text(json.dumps({
        "verdict": verdict, "run": {"level": level, "seed": seed, "cpu_seconds": 10 * value},
        "metrics": [{"name": n, "value": value} for n in names]}))


def test_the_worst_reference_row_counts_and_other_rows_do_not(tmp_path):
    for level, prefix in ((2, "l2"), (3, ""), (4, "l4")):
        run(tmp_path, f"reference@{prefix}s1", level, 1)
        run(tmp_path, f"reference@{prefix}s2", level, 2, seed=2)
        run(tmp_path, f"reference@{prefix}s1-again", level, 1)
        run(tmp_path, f"ring_7@{prefix}s1", level, 99, "fail")
    rows = margins.margins(margins.references(tmp_path))
    assert len(rows) == len(margins.LIMITS) and {r["draws"] for r in rows} == {2}
    assert all("s2" in r["worst_draw"] and r["margin"] == round((r["limit"] - r["worst"]) / r["limit"], 3) for r in rows)


def test_a_reference_that_fails_gives_no_margin(tmp_path):
    run(tmp_path, "reference@s1", 3, 1, "fail")
    with pytest.raises(SystemExit):
        margins.references(tmp_path)


def test_the_committed_file_belongs_to_the_limits_of_this_tree():
    path = ROOT / "docs/margins.json"
    if not path.exists():
        pytest.skip("no reference runs with these limits yet")
    doc = json.loads(path.read_text())
    assert [(r["level"], r["check"], r["limit"]) for r in doc["margins"]] == [(lv, c, lim) for lv, c, _, _, _, lim in margins.LIMITS]
    assert {r["check"] for r in doc["margins"]} | set(doc["not_numeric"]) == {
        row["id"] for level in lab_results.LEVELS.values() for row in level.rows()}
