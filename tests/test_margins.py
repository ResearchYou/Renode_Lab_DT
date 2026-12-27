"""margins.py takes the worst of the reference rows' logs and names the seed."""
import json

import corridor
import margins
import pytest


def test_the_worst_of_each_limit_over_the_reference_rows(tmp_path):
    for seed in (1, 2):
        row = tmp_path / f"p1/reference@s{seed}/output"
        corridor.write_logs(corridor.Plant(seed, level=1).run(), row / "run1")
        (row / "results.json").write_text(json.dumps({"verdict": "pass", "run": {"seeds": [seed]}}))
    runs = margins.reference_runs([tmp_path])
    rows = margins.margin_rows(runs)
    assert sorted(runs) == [1, 2] and len(rows) == len(margins.ROWS)
    for r in rows:
        assert r["draws"] == 2 and r["worst_draw"] in ("seed 1", "seed 2")
    by = {r["quantity"]: r for r in rows}
    assert by["longest start-up all red"]["worst"] == max(runs[s]["red_max"] for s in runs).__round__(3)
    assert by["shortest vehicle green"]["margin"] == round((by["shortest vehicle green"]["worst"] - 1000) / 1000, 4)


@pytest.mark.parametrize("level", [2, 3])
def test_a_later_level_is_measured_with_its_own_quantities(tmp_path, level):
    row = tmp_path / "p1/reference@s1/output"
    corridor.write_logs(corridor.Plant(1, level=level).run(), row / "run1")
    (row / "results.json").write_text(json.dumps({"verdict": "pass", "run": {"seeds": [1]}}))
    rows = margins.margin_rows(margins.reference_runs([tmp_path], level), level)
    assert {r["level"] for r in rows} == {level}
    names = {r["check"] for r in rows}
    assert "corridor-offset" in names and ("preemption" in names) == (level == 3)
    assert "longest start-up all red" not in {r["quantity"] for r in rows}
