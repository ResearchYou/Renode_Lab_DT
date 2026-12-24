"""The class page: first passes, lost checks, similarity that sees through renaming."""

import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import class_view as cv  # noqa: E402

STARTER = "int step(int a) { if (a > 3) { return a * 2 + 1; } return 0; }\n"
SOLUTION = "int f(int v) { int s = 0; for (int i = 0; i < v; i++) { s += i * 7; if (s > 90) { s = 90; } } return s; }\n"
RENAMED = SOLUTION.replace("s", "total").replace("v", "limit").replace("7", "9") + "// mine\n"
OTHER = "int g(const char *p) { while (*p) { p++; } return *p == 0 ? 1 : (p[0] ^ p[1]) & ~p[2] | p[3]; }\n"


def add(root: Path, student: str, number: int, states: dict, source: str = STARTER, **extra) -> None:
    run = root / f"t1--{student}--20261224T000000Z" / "private" / "runs" / f"r{number:02d}"
    (run / "output").mkdir(parents=True)
    checks = [{"id": k, "title": f"Title {k}", "passed": v} for k, v in states.items()]
    (run / "output" / "results.json").write_text(json.dumps({
        "scenario": {"title": "Tank <1>"}, "passed": all(states.values()), "checks": checks,
        "score": {"percent": 50.0}, **extra}))
    with tarfile.open(run / "firmware.tgz", "w:gz") as tar:
        info = tarfile.TarInfo("src/main.c")
        info.size = len(source)
        tar.addfile(info, io.BytesIO(source.encode()))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    add(tmp_path, "ana", 1, {"a": False, "b": True})
    add(tmp_path, "ana", 2, {"a": True, "b": True}, STARTER + SOLUTION)
    add(tmp_path, "bob", 1, {"a": False, "b": True})
    add(tmp_path, "bob", 2, {"a": False, "b": False}, STARTER + RENAMED)
    add(tmp_path, "cat", 1, {"a": False, "b": True}, STARTER + OTHER)
    add(tmp_path, "cat", 2, {"a": True, "b": True}, void=True)
    (tmp_path / "t1--dan--20261224T000000Z" / "private").mkdir(parents=True)
    (tmp_path / "t2--zoe--20261224T000000Z" / "private").mkdir(parents=True)
    return tmp_path


def test_checks_hardest_first_with_first_and_lost_passes(root):
    rows = cv.check_rows(cv.students(root, "t1"))
    assert [(r["id"], round(r["rate"], 2), r["failed_runs"]) for r in rows] == [("a", 0.33, 4), ("b", 0.67, 1)]
    assert rows[0]["first"] == {"ana": 2, "bob": None, "cat": None}
    assert rows[1]["first"]["bob"] == 1 and rows[1]["last"]["bob"] is False


def test_void_runs_do_not_count(root):
    assert [len(p["runs"]) for p in cv.students(root, "t1")] == [2, 2, 1, 0]


def test_similarity_ignores_names_and_the_starter(root, tmp_path):
    starter = tmp_path / "starter"
    starter.mkdir()
    (starter / "main.c").write_text(STARTER)
    rows = cv.similarity(cv.students(root, "t1"), starter)
    assert (rows[0]["a"], rows[0]["b"], rows[0]["share"]) == ("ana", "bob", 1.0)
    assert all(r["share"] < 0.3 for r in rows[1:])


def test_page(root, tmp_path):
    out = tmp_path / "class.html"
    assert cv.main([str(root), "--round", "t1", "--output", str(out)]) == 0
    page = out.read_text()
    assert "4 students, 3 with a judged run, 1 passed, median 2 runs to the first pass." in page
    assert "Tank &lt;1&gt;: the class" in page and "zoe" not in page
    assert '<td class="n no">lost</td>' in page and '<td class="n no">never</td>' in page
    assert "Similar solutions" not in page  # no starter given


def test_a_damaged_upload_is_skipped(tmp_path):
    (tmp_path / "x.tgz").write_bytes(b"not a tar")
    assert cv.sources_of(tmp_path / "x.tgz") == {}
    assert cv.sources_of(tmp_path / "missing.tgz") == {}


def test_two_sessions_of_one_student_stay_apart(root):
    (root / "t1--ana--20261225T000000Z").mkdir()
    assert [p["name"] for p in cv.students(root, "t1")] == ["ana", "ana (2)", "bob", "cat", "dan"]
