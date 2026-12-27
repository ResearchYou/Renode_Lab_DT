"""margins.py takes the worst of the reference rows' logs and names the seed."""
import json

import corridor
import margins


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
