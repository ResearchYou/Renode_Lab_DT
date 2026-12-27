"""The budget audit on a small made-up runs directory."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BIN))
import budget_audit as audit  # noqa: E402

IMAGE = "10.0.0.1:5000/renode-lab/demo:d1-l1"
DIGEST = "sha256:" + "a" * 64


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def row(pod: Path, label: str, cpu: float, exit_code: int = 0, **run: object) -> None:
    facts = {"seed": 1, "planned_s": 30.0, "cpu": cpu, "wall": cpu * 1.2, **run}
    write(pod / "output/batch" / label / "results.json", json.dumps({"run": facts, "checks": []}))
    write(pod / "output/batch" / label / "output/plant.log", "1000000 A\n2000000 B\n30000000 END\n")


def pod(runs: Path, name: str, rows: dict[str, tuple]) -> Path:
    folder = runs / name
    write(folder / "metrics.json", json.dumps({"image": IMAGE, "image_id": DIGEST, "status": "completed",
                                               "cmd": "sh .lab-batch/run.sh", "job_created": 1}))
    write(folder / "ROWS.tsv", "".join(f"{label}\t{label.partition('@')[0]}\tDEMO_SEED=1\n" for label in rows))
    write(folder / "output/batch/table.tsv", "label\texit\tverdict\n" + "".join(
        f"{label}\t{code}\t{'pass' if code == 0 else 'fail'}\n" for label, (_, code, _) in rows.items()))
    for label, (cpu, code, extra) in rows.items():
        row(folder, label, cpu, code, **extra)
    return folder


@pytest.fixture
def made(tmp_path: Path) -> tuple[dict, Path, dict]:
    runs = tmp_path / "runs"
    stopped = {"cpu_exceeded": True, "last_trusted_event_s": 6.0}
    pod(runs, "a", {"reference@s1": (40.0, 0, {}), "spin@s1": (100.0, 1, stopped)})
    pod(runs, "b", {"reference@s1": (80.0, 0, {}), "ref_void@s1": (99.0, 3, {})})
    write(tmp_path / "tree/grade.py", "import x\n\nCPU_BUDGET_S = 100\n")
    sources = {"worktrees": str(tmp_path), "scenarios": {"demo": {
        "image": "demo", "record": {"worktree": "tree", "images": {1: "d1-l1"}}}}}
    part = audit.Part("", "grade.py", r"^CPU_BUDGET_S", 100, 110, keys=("cpu", "wall"))
    specs = {"demo": audit.Spec([part], False, "end only", [("plant.log", r"(\d+) ", 1e-6)], stamp="yes")}
    return sources, runs, specs


def test_a_row_of_the_table(made) -> None:
    sources, runs, specs = made
    [found] = audit.audit(sources, runs, specs)

    assert (found.budget, found.planned, found.where) == ("100", "30.0", "grade.py:3")
    assert sorted(u.cpu for u in found.uses) == [40.0, 80.0] and found.ratio == 1.25
    factor, low, high = found.spread
    assert factor == 2.0 and (low.run, high.run) == ("a reference@s1", "b reference@s1")
    assert found.stopped == "1 stopped: reached 0.20 of the plan (e.g. a spin@s1)"
    assert found.wall == "100 x 1.20 = 120 s, run limit 110: NO; outside the run not on disk"
    assert found.stamps == ["`plant.log`: 3 timed lines, longest gap 28 s of 30 s, e.g. `30000000 END`"]


def test_the_groups_and_what_would_change(made) -> None:
    sources, runs, specs = made
    text = audit.markdown(audit.audit(sources, runs, specs), specs)

    assert "## Budget over most under 1.5: 1 levels of record" in text
    assert "- demo 1: 1.25. Change: budget 100 -> 240 s (3 x 80) at grade.py:3" in text
    assert "## D1 cannot apply: 1 levels of record" in text and "A stamp pattern: yes." in text


def test_runs_that_are_not_there_are_not_estimated(made, tmp_path) -> None:
    sources, _, specs = made
    (tmp_path / "empty").mkdir()
    [found] = audit.audit(sources, tmp_path / "empty", specs)
    text = audit.markdown([found], specs)

    assert not found.uses and found.ratio is None
    assert "| 0 | not on disk | not on disk | not on disk | not on disk | not on disk |" in text
    assert "no ratio on disk: demo 1." in text


def test_a_raised_budget_that_the_pace_rule_would_void_is_said(made) -> None:
    sources, runs, specs = made
    specs["demo"].judge = True
    [found] = audit.audit(sources, runs, specs)

    assert "NOT the number alone" not in audit.change_for(found)  # 0.20 of the plan at 100 s, 0.48 at 240 s
    found.stopped_fraction = 0.3
    assert "about 0.72, which the pace rule would void" in audit.change_for(found)
