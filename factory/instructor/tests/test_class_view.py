"""The class page: first passes, lost checks, similarity that sees through renaming."""

import hashlib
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


def record(root: Path, student: str, number: int, start: str = "10:00:00", end: str = "10:00:30",
           source: str | None = "aa", passed: bool | None = None, raw: str | None = None) -> None:
    """A platform run folder ``rNNN``; results.json only when ``passed`` is given."""
    run = root / f"demo--{student}--20261224T000000Z" / "private" / "runs" / f"r{number:03d}"
    run.mkdir(parents=True)
    (run / "record.json").write_text(raw if raw is not None else json.dumps({
        "started_utc": f"2026-12-24T{start}Z", "ended_utc": f"2026-12-24T{end}Z", "source_sha256": source}))
    if passed is not None:
        (run / "output").mkdir()
        (run / "output" / "results.json").write_text(json.dumps(
            {"passed": passed, "checks": [{"id": "a", "passed": passed}]}))


def test_records_count_every_run_and_time_the_first_pass(tmp_path):
    record(tmp_path, "ana", 1, "10:00:00", source="x")
    record(tmp_path, "ana", 2, "10:05:00", source="x")
    record(tmp_path, "ana", 3, "10:10:00", source="y", passed=False)
    record(tmp_path, "ana", 4, "10:20:00", "10:22:30", source="y", passed=True)
    record(tmp_path, "ana", 5, "10:30:00", "10:40:00", source="y", passed=True)
    record(tmp_path, "dan", 1, source=None, passed=False)
    ana, dan = cv.students(tmp_path, "demo")
    assert (ana["started"], ana["unjudged"], ana["minutes_to_pass"], ana["same_source"]) == (5, 2, 22.5, 3)
    assert (dan["started"], dan["unjudged"], dan["minutes_to_pass"], dan["same_source"]) == (1, 0, None, None)
    assert [r["results"]["passed"] for r in ana["runs"]] == [False, True, True]
    page = cv.render([ana, dan], [], "demo")
    assert (ana["pass_run"], dan["pass_run"]) == (4, None)
    assert "1 passed, median 4 runs to the first pass, median 22.5 minutes to the first pass. Runs are" in page
    assert "<th>Runs</th><th>Not judged</th><th>Minutes to pass</th><th>Same source again</th>" in page
    assert ('<td>ana</td><td class="n ok">run 4</td><td class="n">5</td><td class="n">2</td>'
            '<td class="n">22.5</td><td class="n">3</td>') in page
    assert ('<td>dan</td><td class="n no">no</td><td class="n">1</td><td class="n">0</td>'
            '<td class="n">-</td><td class="n">-</td>') in page


@pytest.mark.parametrize("raw", ["{not json", "[1]", "{}", '{"started_utc": 5, "source_sha256": []}'])
def test_a_broken_record_still_counts_as_a_run(tmp_path, raw):
    record(tmp_path, "ana", 1, raw=raw)
    record(tmp_path, "ana", 2, passed=True)
    (ana,) = cv.students(tmp_path, "demo")
    assert (ana["started"], ana["unjudged"], ana["minutes_to_pass"], ana["same_source"]) == (2, 1, None, 0)


def test_runs_are_read_in_numeric_order(tmp_path):
    record(tmp_path, "ana", 100, "12:00:00", "12:01:00", source="b", passed=True)
    record(tmp_path, "ana", 10, "11:00:00", "11:30:00", source="b", passed=True)
    record(tmp_path, "ana", 9, "10:00:00", source="a", passed=False)
    for number in (100, 9, 10):  # persona layout, two and three digits
        add(tmp_path, "bob", number, {"a": number > 9}, score={"percent": number})
    (ana,) = cv.students(tmp_path, "demo")
    assert (ana["minutes_to_pass"], ana["same_source"]) == (90.0, 1)
    (bob,) = cv.students(tmp_path, "t1")
    assert [r["results"]["score"]["percent"] for r in bob["runs"]] == [9, 10, 100]


def test_a_persona_round_keeps_its_page(root, tmp_path):
    starter = tmp_path / "starter"
    starter.mkdir()
    (starter / "main.c").write_text(STARTER)
    people = cv.students(root, "t1")
    for key in ("started", "unjudged", "pass_run", "minutes_to_pass", "same_source"):
        assert [p[key] for p in people] == [None] * 4
    page = cv.render(people, cv.similarity(people, starter), "t1")
    # SHA-256 of the page that class_view.py made from this fixture before it read run records.
    digest = hashlib.sha256(page.encode()).hexdigest()
    assert digest == "3abc1882d2ccff65a21e2f97743137ecaa45e2f4a195b64afe49187e4158aa21"
