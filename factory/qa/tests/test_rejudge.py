import json

import rejudge
from adapters import ADAPTERS


def test_moved_verdicts_and_nested_metrics(adapter, tree, make_run, tmp_path):
    make_run("v1/good", stored={"rate": True, "value": True})
    make_run("v1/stale", beats=4, stored={"rate": True, "value": True, "build": True})
    nested = tmp_path / "runs/v1/good/output/output"
    (nested / "metrics.json").write_text("{}")  # the run's own file, not a second run
    (nested / "logs/metrics.json").write_text("{}")
    root = tmp_path / "runs"
    runs = rejudge.stored_runs(adapter, [root], ["v1*"])
    assert [name for name, _ in runs] == ["v1/good", "v1/stale"]
    good, stale = rejudge.rejudge(adapter, tree, runs, 2)
    assert good.moved == {} and good.image == "mini:v1"
    assert stale.moved == {"rate": ("PASS", "FAIL")}  # `build` is not judged from logs: left out
    text = rejudge.render("mini", "abc", [good, stale])
    assert "2 runs; 0 of them kept no verdict" in text
    assert "| mini:v1 | 2 | 1 | 1 | 0 | 1 | 1 | 0 |" in text
    assert "| v1/stale | rate | PASS | FAIL | beats=4 |" in text


def test_a_name_that_does_not_match_is_left_out(adapter, make_run, tmp_path):
    make_run("other/good")
    assert rejudge.stored_runs(adapter, [tmp_path / "runs"], ["v1*"]) == []


def test_a_crash_is_counted(adapter, tree, make_run, tmp_path, monkeypatch, capsys):
    make_run("v1/dead", extra="BOOM\n", stored={"rate": True})
    monkeypatch.setitem(ADAPTERS, "mini", adapter)
    out = tmp_path / "out"
    assert rejudge.main(["mini", str(tmp_path / "runs"), "--tree", str(tree), "--match", "v1", "--out", str(out)]) == 0
    assert "1 validator crashes" in capsys.readouterr().out
    assert json.loads((out / "rejudge-mini.json").read_text())[0]["now"] == {"validator-crash": "FAIL"}


def test_overall():
    assert [rejudge.overall(v) for v in ({}, {"a": "PASS"}, {"a": "PASS", "b": "FAIL"}, {"a": "FAIL", "b": "NOT JUDGED"})] \
        == ["none", "pass", "fail", "void"]
