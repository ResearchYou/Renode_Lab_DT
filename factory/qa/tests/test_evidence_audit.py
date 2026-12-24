import json

import evidence_audit as ea
from adapters import ADAPTERS, CRASH, find_logs


def rows(*items):
    return {"a.log": [(t, k, text) for t, k, text in items]}


def test_silence_takes_only_the_window():
    files = rows((0, "x", "x0"), (5, "x", "x5"), (5, "y", "y5"), (9, "x", "x9"))
    out, gone = ea.silence(files, "x", 4, 9)
    assert gone == 1 and [r[2] for r in out["a.log"]] == ["x0", "y5", "x9"]


def test_thin_counts_lines_at_one_time_as_one_event():
    files = rows(*[(t, "x", f"{t}{half}") for t in range(6) for half in "ab"], (7, "y", "y"))
    out, gone = ea.thin(files, "x")
    assert [r[2] for r in out["a.log"]] == ["0a", "0b", "3a", "3b", "y"] and gone == 8


def test_freeze_keeps_the_first_value_and_other_fields():
    files = rows((0, "x", "x v=1 w=5"), (1, "x", "x v=2 w=6"), (2, "y", "y v=3"))
    out, changed = ea.freeze(files, "x", "v")
    assert changed == 1 and [r[2] for r in out["a.log"]] == ["x v=1 w=5", "x v=1 w=6", "y v=3"]


def test_cut_ends_every_file():
    assert ea.cut(rows((0, "x", "a"), (5, "x", "b")), 5) == rows((0, "x", "a"))


def test_audit_finds_the_holes_of_the_validator(adapter, tree, make_run):
    base, changes = ea.audit(adapter, tree, find_logs(adapter, make_run("good")), jobs=2)
    assert set(base) == {"rate", "value"}
    by = {(c.op, c.target, c.detail): c for c in changes}
    assert set(by["silence", "BEAT", ""].moved) == {"rate", "value"}
    assert by["thin", "BEAT", "one in three kept"].noticed
    assert set(by["freeze", "BEAT", "value"].moved) == {"value"}
    # the planted holes: a field and an event nobody reads
    assert not by["freeze", "BEAT", "noise"].noticed
    assert not by["silence", "MARK #" if ("silence", "MARK #", "") in by else "MARK t=", ""].noticed
    # one missing beat is allowed, and the changed message says the check read it
    gaps = [c for c in changes if c.op == "gap" and c.target == "BEAT"]
    assert gaps and all(not c.noticed and c.read_by for c in gaps)
    assert not by["console", "console.log", ""].noticed
    text = ea.render("mini", "good", "abc", base, changes)
    assert "every one of 10 windows" in text and "`BEAT` | noise" in text
    assert "no verdict moves" in text


def test_a_validator_crash_is_reported_as_such(adapter, tree, make_run):
    (tree / "check.py").write_text((tree / "check.py").read_text().replace('if not text:', 'if len(beats) < 3:\n    raise SystemExit("no beats")\nif not text:'))
    _, changes = ea.audit(adapter, tree, find_logs(adapter, make_run("good")), jobs=2)
    silent = next(c for c in changes if c.op == "silence" and c.target == "BEAT")
    assert silent.moved == {CRASH: "no beats"}


def test_cli_refuses_a_run_that_does_not_pass(adapter, tree, make_run, monkeypatch, tmp_path, capsys):
    monkeypatch.setitem(ADAPTERS, "mini", adapter)
    args = ["mini", "--tree", str(tree), "--out", str(tmp_path / "out"), "--run"]
    assert ea.main(args + [str(make_run("short", beats=4))]) == 2
    assert "does not pass before any change: rate" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
    assert ea.main(args + [str(make_run("good"))]) == 0
    assert json.loads((tmp_path / "out/evidence-mini.json").read_text())["run"] == "good"
