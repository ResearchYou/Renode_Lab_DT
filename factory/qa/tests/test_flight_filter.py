import json
import shutil

import flight_filter as ff
import pytest


@pytest.fixture
def tree(tmp_path):
    src = tmp_path / ff.SOURCE
    src.mkdir(parents=True)
    for module in ff.MODULES:
        (src / module).write_text("int a;\nint b;\n")
    (tmp_path / "trusted/mutations").mkdir(parents=True)
    (tmp_path / "trusted/native/include").mkdir(parents=True)
    return tmp_path


def test_mutants_become_whole_files(tree, tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps([{"file": "health.c", "line": 2, "column": 4, "operator": "crp", "variant": 1,
                                 "text": "int c;"}]))
    assert ff.from_mutants(tree, path) == {"health_2_4_crpb": {"health.c": "int a;\nint c;\n"}}
    assert ff.from_mutants(tree, path, {"ror"}) == {}


def test_the_first_failed_flight_ends_the_mutant(tree, monkeypatch):
    flown = []

    def fly(tree, library, seed, work):
        flown.append(seed)
        if seed == 304:
            raise ValueError("nan")
        return {"hover": (seed != 302, "0.4 m")}
    monkeypatch.setattr(ff, "build", lambda *a: "")
    monkeypatch.setattr(ff, "fly", fly)
    assert ff.judge((str(tree), "m", {}, (301, 302, 303)))[1]["failed"] == {"hover": [302]}
    assert ff.judge((str(tree), "m", {}, (304, 301)))[1]["failed"] == {"simulation": [304]}
    assert flown == [301, 302, 304]


@pytest.mark.skipif(shutil.which("patch") is None, reason="needs patch")
def test_only_patches_of_the_three_modules_are_flown(tree):
    body = "--- a/{0}\n+++ b/{0}\n@@ -1,2 +1,2 @@\n int a;\n-int b;\n+int z;\n"
    folder = tree / "trusted/mutations"
    (folder / "in.patch").write_text(body.format(ff.SOURCE / "control.c"))
    (folder / "out.patch").write_text(body.format(ff.SOURCE / "main.c"))
    assert ff.from_patches(tree) == {"in": {"control.c": "int a;\nint z;\n"}}


def test_outcomes_and_table():
    results = {"dead": {"failed": {"hover": [301]}, "details": {}}, "alive": {"failed": {}, "details": {}},
               "broken": {"error": "syntax"}}
    assert [ff.outcome(r) for r in results.values()] == ["killed", "survived", "not built"]
    rows = [line for line in ff.render("abc", (301, 302), results, "T").splitlines() if line.startswith("| ")]
    assert rows[1:] == ["| alive | survived | none |", "| dead | killed | hover (301) |", "| broken | not built | syntax |"]


@pytest.mark.skipif(shutil.which("cc") is None, reason="needs cc")
def test_a_module_that_does_not_compile_is_reported(tree):
    name, result = ff.judge((str(tree), "bad", {"fusion.c": "int a\n"}, (301,)))
    assert name == "bad" and "error" in result
