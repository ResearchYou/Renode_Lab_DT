"""tests/margins.py --runs: rows from the numbers in Renode's results.json."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import margins  # noqa: E402

TEMPLATE = [
    {"check": "accuracy", "level": 1, "quantity": "largest clock error", "unit": "ns", "sense": "max", "limit": 1000},
    {"check": "request-rate", "level": 1, "quantity": "fewest Delay_Req in a second", "unit": "1", "sense": "min",
     "limit": 2},
]


def write_run(folder: Path, seed: int, metrics: dict, verdict: str = "pass", passed: bool = True,
              void: bool = False) -> Path:
    run_dir = folder / "output" / "batch" / f"reference@s{seed}"
    run_dir.mkdir(parents=True)
    doc = {
        "run": {"seed": seed, "level": 1},
        "verdict": verdict,
        "passed": passed,
        "void": void,
        "metrics": [{"name": name, "value": value} for name, value in metrics.items()],
    }
    path = run_dir / "results.json"
    path.write_text(json.dumps(doc))
    return path


def test_a_row_is_computed_from_a_small_results_json(tmp_path):
    write_run(tmp_path, 3, {"accuracy.largest clock error": 120, "request-rate.fewest Delay_Req in a second": 5})
    write_run(tmp_path, 4, {"accuracy.largest clock error": 400, "request-rate.fewest Delay_Req in a second": 3})
    runs = margins.read_renode_runs([tmp_path], TEMPLATE)
    rows = margins.rows_from_runs(runs, TEMPLATE)
    assert [(row["check"], row["level"], row["worst"], row["worst_draw"], row["draws"], row["margin"])
            for row in rows] == [
        ("accuracy", 1, 400, "seed 4", 2, 0.6),
        ("request-rate", 1, 3, "seed 4", 2, 0.5),
    ]
    assert rows[0]["drawn"] == "Renode, seeds 3, 4"


def test_a_failed_run_is_an_error(tmp_path):
    write_run(tmp_path, 7, {"accuracy.largest clock error": 100, "request-rate.fewest Delay_Req in a second": 4},
              verdict="fail", passed=False)
    with pytest.raises(ValueError, match=r"reference@s7.*did not pass"):
        margins.read_renode_runs([tmp_path], TEMPLATE)


def test_a_missing_number_is_an_error_naming_the_run(tmp_path):
    write_run(tmp_path, 7, {"accuracy.largest clock error": 100})
    with pytest.raises(ValueError, match=r"reference@s7.*lacks the number for request-rate\.fewest Delay_Req in a second"):
        margins.read_renode_runs([tmp_path], TEMPLATE)
