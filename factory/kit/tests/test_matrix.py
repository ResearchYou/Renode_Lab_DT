"""labkit.matrix: the EXPECTED format, the classes, and the pack for `lab batch`."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from labkit import matrix
from labkit.matrix import MatrixError, main, parse_expected

FIXTURE = Path(__file__).parent / "fixtures" / "gt20rv"
RUNNER = Path(__file__).resolve().parents[2] / "remote" / "lab-batch-runner.py"


# --- EXPECTED

def test_expected_reads_every_field() -> None:
    expected = parse_expected("""
        # a comment
        host-suite: native-tests,unit
        a: always=x,y sometimes=z   # trailing comment
        b: always=- sometimes=- class=equivalent note=the compiler emits class=same code
    """)
    assert expected.host_suite == {"native-tests", "unit"}
    assert expected.mutants["a"] == matrix.Expectation(frozenset("xy"), frozenset("z"))
    assert expected.mutants["b"].declared == "equivalent"
    assert expected.mutants["b"].note == "the compiler emits class=same code"


def test_levels_share_the_lines_before_the_first_section() -> None:
    text = "host-suite: h\nboth: always=x sometimes=-\n[level 1]\na: always=- sometimes=- class=not-applicable\n[level 2]\na: always=y sometimes=-\n"
    assert parse_expected(text, "1").mutants["a"].declared == "not-applicable"
    level2 = parse_expected(text, "2")
    assert level2.mutants["a"].always == {"y"} and "both" in level2.mutants and level2.host_suite == {"h"}
    with pytest.raises(MatrixError, match="--level"):
        parse_expected(text)
    with pytest.raises(MatrixError, match=r"no \[level 3\]"):
        parse_expected(text, "3")


@pytest.mark.parametrize("line, message", [
    ("a x,y", "needs `name"),
    ("a: always=x", "needs always= and sometimes="),
    ("a: always=x sometimes=x", "both always and sometimes"),
    ("a: always=x sometimes=", "empty check id"),
    ("a: always=- sometimes=- class=not_required", "class must be one of"),
    ("a: always=x sometimes=- class=equivalent", "contradicts"),
    ("host-suite: x\na: always=x sometimes=- class=host-only", "needs note="),
    ("host-suite: x\na: always=- sometimes=x class=host-only note=why", "needs the host suite's check"),
    ("host-suite: x\na: always=x,y sometimes=- class=host-only note=why", "names y, not in the host-suite"),
    ("a: always=x sometimes=- class=host-only note=why", "names x, not in the host-suite"),
    ("a: always=x sometimes=- why=y", "unexpected"),
    ("a: always=- sometimes=x,y any=x", "two checks or more"),
    ("a: always=- sometimes=x any=x,y", "any= names what sometimes= does not: y"),
    ("a: always=- sometimes=x,y any=x,y class=not-required", "contradicts any="),
    ("a: always=x sometimes=-\na: always=x sometimes=-", "line 2: second line for a"),
    ("host-suite: x", "names no mutant"),
])
def test_bad_expected_is_refused(line: str, message: str) -> None:
    with pytest.raises(MatrixError, match=message):
        parse_expected(line)


# --- classes

ALL = ("native-tests", "limit", "rate", "crc", "log-only")


def results(failed: str = "", *, built: bool = True, void: bool = False) -> dict:
    bad = set(filter(None, failed.split(",")))
    return {"passed": not bad, "void": void, "build": {"ok": built},
            "checks": [{"id": i, "passed": i not in bad, "required": i != "log-only", "detail": f"{i} {i in bad}"}
                       for i in ALL]}


def batch(root: Path, rows: dict[str, dict | str]) -> Path:
    """A `lab batch` output; a string instead of results is the verdict of a row without any."""
    out = root / "output" / "batch"
    out.mkdir(parents=True)
    lines = ["label\texit\tverdict\tfailed\tseconds\tpeak_mib"]
    for label, doc in rows.items():
        (out / label).mkdir()
        verdict = doc if isinstance(doc, str) else ("pass" if doc["passed"] else "fail")
        if isinstance(doc, dict):
            (out / label / "results.json").write_text(json.dumps(doc))
        lines.append(f"{label}\t0\t{verdict}\t-\t1\t-")
    (out / "table.tsv").write_text("\n".join(lines) + "\n")
    return root


def judge(tmp_path: Path, line: str, *runs: dict | str, **more: dict | str) -> matrix.Comparison:
    rows: dict[str, dict | str] = {"reference@s0": results()}
    rows |= {f"m@s{i}": run for i, run in enumerate(runs)} | {k.replace("_at_", "@"): v for k, v in more.items()}
    expected = parse_expected(f"host-suite: native-tests\nm: {line}\n")
    return matrix.compare(expected, matrix.collect([batch(tmp_path, rows)])[0])


@pytest.mark.parametrize("line, runs, klass, ok", [
    ("always=limit sometimes=-", ["limit", "limit"], "killed-by-run-check", True),
    ("always=limit sometimes=rate", ["limit", "limit,rate"], "killed-by-run-check", True),
    ("always=- sometimes=limit,rate", ["limit", "rate"], "killed-by-run-check", True),
    ("always=- sometimes=limit,rate,crc any=limit,rate", ["limit", "rate,crc"], "killed-by-run-check", True),
    ("always=- sometimes=limit,rate,crc any=limit,rate", ["limit", "crc"], "mismatch", False),  # killed, not as predicted
    ("always=native-tests sometimes=-", ["native-tests", "native-tests"], "host-suite-only", True),
    ("always=native-tests sometimes=limit", ["native-tests", "native-tests,limit"], "host-suite-only", True),
    ("always=- sometimes=-", ["", ""], "survives", False),
    ("always=- sometimes=limit", ["limit", ""], "survives", False),        # one lucky seed is no kill
    ("always=log-only sometimes=-", ["log-only", "log-only"], "survives", False),  # does not fail the run
    ("always=- sometimes=- class=equivalent", ["", ""], "equivalent", True),
    ("always=- sometimes=- class=not-required", ["", ""], "not-required", True),
    ("always=- sometimes=limit class=not-required", ["limit", ""], "not-required", True),
    ("always=- sometimes=limit class=equivalent", ["limit", ""], "mismatch", False),
    ("always=- sometimes=limit class=not-required", ["limit", "limit"], "mismatch", False),
    ("always=native-tests sometimes=- class=host-only note=why", ["native-tests", "native-tests"], "host-only", True),
    ("always=native-tests sometimes=limit class=host-only note=why", ["native-tests,limit", "native-tests"], "host-only", True),
    ("always=native-tests sometimes=- class=host-only note=why", ["native-tests", ""], "mismatch", False),  # a survivor
    ("always=native-tests sometimes=limit class=host-only note=why", ["native-tests,limit"], "host-only", True),
    ("always=limit sometimes=-", ["limit", ""], "mismatch", False),
    ("always=limit sometimes=-", ["limit", "limit,rate"], "mismatch", False),
])
def test_classes(tmp_path: Path, line: str, runs: list[str], klass: str, ok: bool) -> None:
    result = judge(tmp_path, line, *map(results, runs))
    assert result.rows[0].klass == klass, result.rows[0].problems
    assert result.ok is ok


@pytest.mark.parametrize("verdict", ["timeout", "crash", "not-run", "inconsistent", "void"])
def test_a_run_without_a_verdict_is_never_a_kill(tmp_path: Path, verdict: str) -> None:
    result = judge(tmp_path, "always=limit sometimes=-", results("limit"), verdict)
    assert result.rows[0].klass == "mismatch"
    assert result.rows[0].problems == (f"{verdict} at s1",)


def test_a_mutant_that_was_not_run_at_a_setting_is_a_mismatch(tmp_path: Path) -> None:
    expected = parse_expected("m: always=limit sometimes=-\nn: always=limit sometimes=-\n"
                              "gone: always=limit sometimes=-\nna: always=- sometimes=- class=not-applicable\n")
    runs = batch(tmp_path, {"m@s0": results("limit"), "m@s1": results("limit"), "n@s0": results("limit")})
    rows = {r.mutant: r for r in matrix.compare(expected, matrix.collect([runs])[0]).rows}
    assert rows["m"].klass == "killed-by-run-check"
    assert rows["n"].problems == ("not run at s1",)
    assert rows["gone"].problems == ("not run",)
    assert rows["na"].klass == "not-applicable"


def test_a_mutant_that_does_not_build_is_no_kill(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=limit,rate sometimes=-", results("limit,rate", built=False))
    assert result.rows[0].klass == "mismatch"
    assert result.rows[0].problems == ("did not build at s0",)


def test_firmware_that_must_not_build_is_a_harness_row_and_no_mutant(tmp_path: Path) -> None:
    rows = {"reference": results(), "m": results("limit"), "bad": results(built=False)}
    rows["bad"]["checks"] = [{"id": "build", "passed": False, "detail": "undefined reference to `not_there'"}]
    rows["bad"]["passed"] = False
    expected = parse_expected("m: always=limit sometimes=-\nbad: always=build sometimes=-\n")
    result = matrix.compare(expected, matrix.collect([batch(tmp_path, rows)])[0])
    assert result.ok and [row.klass for row in result.rows] == ["killed-by-run-check", "harness"]
    assert "MATRIX mutants=1 killed-by-run-check=1 host-suite-only=0" in matrix.render(result)
    rows["bad"] = results("limit")  # it was built after all
    again = matrix.compare(expected, matrix.collect([batch(tmp_path / "again", rows)])[0])
    assert again.rows[1].klass == "mismatch"


def test_run_checks_that_fail_because_the_host_suite_stopped_the_run_do_not_count(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=native-tests,limit sometimes=-", results("native-tests,limit", built=False))
    assert result.rows[0].klass == "host-suite-only"


def test_checks_not_run_after_a_red_suite_are_a_verdict_not_a_void_run(tmp_path: Path) -> None:
    """labkit's stop_after leaves the later checks with passed null and not_run true (AquaLine, 25 Dec)."""
    doc = results("native-tests")
    for check in doc["checks"]:
        if check["id"] != "native-tests":
            check.update(passed=None, not_run=True)
    path = tmp_path / "results.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    outcome = matrix.read_outcome(path)
    assert not outcome.unjudged
    assert outcome.failed == frozenset({"native-tests"})
    doc["checks"][1].pop("not_run")  # a check without a verdict that was not skipped is still void
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert matrix.read_outcome(path).unjudged == "void"


def test_problems_outside_the_mutants_fail_the_matrix(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=limit sometimes=typo", results("limit"),
                   reference_at_s1=results("rate"), stray_at_s0=results("rate"))
    assert result.rows[0].klass == "killed-by-run-check"
    assert result.problems == [
        "the reference does not pass at s1: rate",
        "stray has runs and no line in EXPECTED",
        "m: sometimes id typo is not a check of any run",
    ]
    assert not result.ok


def test_a_misspelt_host_suite_id_is_a_problem(tmp_path: Path) -> None:
    runs = batch(tmp_path, {"m": results("native-tests")})
    expected = parse_expected("host-suite: native_tests\nm: always=native-tests sometimes=-\n")
    result = matrix.compare(expected, matrix.collect([runs])[0])
    assert result.problems == ["host-suite id native_tests is not a check of any run"]


def test_red_team_rows_must_be_stopped_and_solutions_must_pass(tmp_path: Path) -> None:
    expected = parse_expected("m: always=limit sometimes=-\nforge: always=rate sometimes=limit class=red-team\ndarius: pass note=session 14\n")
    rows = {"reference@s0": results(), "m@s0": results("limit"), "m@s1": results("limit"),
            "forge@s7": results("rate"), "darius@s9": results()}  # at settings of their own
    result = matrix.compare(expected, matrix.collect([batch(tmp_path / "a", rows)])[0])
    assert result.ok and [r.klass for r in result.rows] == ["killed-by-run-check", "red-team", "solution"]
    assert "MATRIX mutants=1 " in matrix.render(result)
    rows |= {"forge@s8": results(), "darius@s9": results("limit")}
    result = matrix.compare(expected, matrix.collect([batch(tmp_path / "b", rows)])[0])
    assert [r.klass for r in result.rows[1:]] == ["mismatch", "mismatch"]
    assert "red-team firmware passes at s8" in result.rows[1].problems
    with pytest.raises(MatrixError, match="needs the checks that stop it"):
        parse_expected("forge: always=- sometimes=- class=red-team\n")


# --- one pack in several directories: YubiKey yk15, 25 December 2026

TWO = "m: always=limit sometimes=-\nn: always=rate sometimes=-\n"
POD1 = {"reference@s1": results(), "m@s2": results("limit"), "n@s1": results("rate")}
POD2 = {"reference@s2": results(), "m@s1": results("limit"), "n@s2": results("rate")}


def compared(*directories: Path) -> matrix.Comparison:
    return matrix.compare(parse_expected(TWO), matrix.collect(directories)[0])


def two_pods(out: Path) -> Path:
    """`lab batch --parallel 2 --out OUT`: p1 and p2 with the tables of the pods."""
    batch(out / "p1", POD1)
    batch(out / "p2", POD2)
    (out / "ROWS.tsv").write_text("# label\ttree\tenvironment\n" + "".join(f"{x}\tbase\t\n" for x in {**POD1, **POD2}))
    return out


def test_a_row_of_one_pod_is_not_missing_in_the_other(tmp_path: Path) -> None:
    out = two_pods(tmp_path / "all")
    for directories in ([out], [out / "p1", out / "p2"]):
        result = compared(*directories)
        assert result.ok, matrix.render(result)
    alone = compared(out / "p1")
    assert [row.problems for row in alone.rows] == [("not run at s1",), ("not run at s2",)]


def test_a_stopped_parallel_batch_has_rows_not_run_and_no_mutant_p2(tmp_path: Path) -> None:
    out = two_pods(tmp_path / "all")
    (out / "p1").rename(tmp_path / "lost")
    result = compared(out)
    assert result.problems == ["the reference does not pass at s1: not-run"]
    assert [row.problems for row in result.rows] == [("not-run at s2",), ("not-run at s1",)]
    (out / "p2/output").rename(tmp_path / "lost2")  # yk15/all-oom: only p2/log.txt came back
    assert {name for name in matrix.collect([out])[0]} == {"reference", "m", "n"}


def test_a_row_run_again_replaces_a_void_one_and_never_hides_a_judged_one(tmp_path: Path) -> None:
    first = batch(tmp_path / "a", {**POD1, **POD2, "n@s2": "timeout"})
    assert compared(first, batch(tmp_path / "b", {"n@s2": results("rate")})).ok
    assert compared(batch(tmp_path / "c", {"n@s2": results("rate")}), first).ok
    result = compared(first, batch(tmp_path / "d", {"n@s2": results("rate"), "m@s1": results()}))
    assert result.rows[0].problems == ("passed at s1 again in d: limit",)
    assert result.rows[1].klass == "killed-by-run-check"  # n needs no second run


def test_single_runs_take_the_directory_as_their_setting(tmp_path: Path) -> None:
    for where, rows in (("s0", {"reference": results(), "m": results("limit"), "n": results("rate")}), ("s1", {"m": results("limit")})):
        batch(tmp_path / where, rows)
    assert compared(tmp_path / "s0", tmp_path / "s1").rows[1].problems == ("not run at s1",)


# --- a finished matrix: GhostTag gt20, reviewer runs at sectors 0 and 8 (24 December 2026)

@pytest.fixture
def gt20rv(tmp_path: Path) -> list[Path]:
    """The run directories as `lab run --collect /workspace/output` left them."""
    for name, doc in json.loads((FIXTURE / "results.json").read_text()).items():
        run = tmp_path / name / "output" / "output"
        run.mkdir(parents=True)
        (run / "results.json").write_text(json.dumps(doc))
    return [tmp_path / "s0", tmp_path / "s8"]


def test_the_gt20_matrix_reads_as_the_review_did(gt20rv: list[Path], capsys) -> None:
    code = main(["compare", "--expected", str(FIXTURE / "EXPECTED"),
                 "--label", r"(?:mut-)?(?P<mutant>(?!ref-|r03).+)", *map(str, gt20rv)])
    out = capsys.readouterr().out
    assert code == 1  # the survivor has no class
    assert ("MATRIX mutants=17 killed-by-run-check=16 host-suite-only=0 survives=1 equivalent=0 "
            "not-required=0 not-applicable=0 host-only=0 red-team=0 solution=0 harness=0 mismatch=0 NOT OK") in out
    assert "arch_rollover_wrong_page: survives" in out
    # What the review missed: these nine trees were copied one level too deep, the image fell
    # back to its starter, and the starter's failures were counted as kills.
    warned = {line.split()[1] for line in out.splitlines() if "the starter's results to the letter" in line}
    assert warned == {"energylie", "energystale", "forgedlines", "ctor", "ctorprio", "interpose",
                      "initarray", "asmsyscall", "includesecret"}


# --- host-only rows may fail listed run checks (UnderDeck no_integral, 26-27 Dec)

def test_host_only_row_may_fail_listed_run_checks_at_every_setting(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=native-tests sometimes=limit,rate class=host-only note=why",
                   results("native-tests,limit"), results("native-tests,limit,rate"))
    assert result.rows[0].klass == "host-only", result.rows[0].problems
    assert result.ok


def test_host_only_marks_a_host_suite_pass_at_one_setting(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=native-tests sometimes=limit class=host-only note=why",
                   results("native-tests,limit"), results("limit"))
    assert result.rows[0].klass == "mismatch"
    assert "declared host-only, but the host suite passed at s1" in result.rows[0].problems


def test_host_only_always_may_not_promise_a_run_check() -> None:
    want = matrix.Expectation(frozenset({"native-tests", "limit"}), frozenset(), "host-only", "why")
    outcome = matrix.Outcome(frozenset({"native-tests", "limit"}), frozenset({"native-tests", "limit"}),
                             frozenset({"native-tests", "limit"}))
    row = matrix.classify("m", want, {"s0": outcome}, ["s0"], frozenset({"native-tests"}))
    assert row.klass == "mismatch"
    assert "declared host-only, but always= promises a run check: limit" in row.problems


def test_host_only_still_reports_an_unlisted_run_check(tmp_path: Path) -> None:
    result = judge(tmp_path, "always=native-tests sometimes=limit class=host-only note=why",
                   results("native-tests,limit,rate"), results("native-tests,limit"))
    assert result.rows[0].klass == "mismatch"
    assert "unexpected at s0: rate" in result.rows[0].problems


def test_host_only_may_name_build_in_always_but_needs_the_suite_check() -> None:
    expected = parse_expected("host-suite: native-tests\n"
                              "m: always=native-tests,build sometimes=- class=host-only note=why\n")
    assert expected.mutants["m"].always == frozenset({"native-tests", "build"})
    with pytest.raises(MatrixError, match="needs the host suite's check"):
        parse_expected("host-suite: native-tests\n"
                       "m: always=build sometimes=- class=host-only note=why\n")


# --- SUPERSEDED rows (UnderDeck's repaired patches, 27 Dec)

def batch_with_id(root: Path, batch_id: str, rows: dict[str, dict | str]) -> Path:
    out = batch(root, rows)
    (root / "metrics.json").write_text(json.dumps({"run_id": batch_id, "status": "completed"}))
    return out


def superseded_file(path: Path, *lines: str) -> Path:
    path.write_text("# rows of repaired patches\n" + "".join(f"{line}\n" for line in lines))
    return path


def test_superseded_rows_are_reported_and_not_judged(tmp_path: Path, capsys) -> None:
    old = batch_with_id(tmp_path / "matrix-l1-1948", "o15-old",
                        {"reference@s0": results(), "m@s0": results()})
    new = batch_with_id(tmp_path / "refly-l1", "o15-new",
                        {"reference@s0": results(), "m@s0": results("limit")})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    sup = superseded_file(tmp_path / "SUPERSEDED", "m@s0\to15-old\trepaired patch")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(old), str(new)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "superseded: 1 rows (m@s0 at o15-old)" in out
    assert "m: killed-by-run-check" in out


def test_runs_of_a_row_that_expected_no_longer_has_are_retired_by_a_superseded_line(tmp_path: Path, capsys) -> None:
    old = batch_with_id(tmp_path / "matrix-l2", "tm10-rows-l2",
                        {"reference@s0": results(), "m@s0": results("limit"), "gone@s0": results()})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    code = main(["compare", "--expected", str(expected), str(old)])
    assert code == 1 and "gone has runs and no line in EXPECTED" in capsys.readouterr().out
    sup = superseded_file(tmp_path / "SUPERSEDED", "gone@s0\ttm10-rows-l2\trow removed: its patch changed a comment only",
                          "other@s0\tanother-level\tretired at the other level")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(old)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "superseded: 1 rows (gone@s0 at tm10-rows-l2)" in out
    assert "no line in EXPECTED" not in out and "names no row" not in out


def test_a_superseded_file_beside_expected_is_read_by_default(tmp_path: Path, capsys) -> None:
    old = batch_with_id(tmp_path / "matrix-l1-1948", "o15-old",
                        {"reference@s0": results(), "m@s0": results()})
    new = batch_with_id(tmp_path / "refly-l1", "o15-new",
                        {"reference@s0": results(), "m@s0": results("limit")})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    superseded_file(tmp_path / "SUPERSEDED", "m@s0\to15-old\trepaired patch")
    code = main(["compare", "--expected", str(expected), str(old), str(new)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "superseded: 1 rows (m@s0 at o15-old)" in out


def test_a_superseded_batch_accepts_the_directory_name(tmp_path: Path, capsys) -> None:
    root = tmp_path / "matrix-l1-1948"
    root.mkdir()
    (root / "ROWS.tsv").write_text("# label\ttree\tenvironment\nreference@s0\tbase\t\nm@s0\tbase\t\n")
    old = batch_with_id(root / "p1", "o15-matrix-l1-1948-p1",
                        {"reference@s0": results(), "m@s0": results()})
    new = batch_with_id(tmp_path / "refly-l1", "o15-new",
                        {"reference@s0": results(), "m@s0": results("limit")})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    sup = superseded_file(tmp_path / "SUPERSEDED", "m@s0\tmatrix-l1-1948/p1\trepaired patch")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(root), str(new)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "superseded: 1 rows (m@s0 at matrix-l1-1948/p1)" in out


def test_a_superseded_line_naming_no_row_is_a_problem(tmp_path: Path, capsys) -> None:
    new = batch_with_id(tmp_path / "refly-l1", "o15-new",
                        {"reference@s0": results(), "m@s0": results("limit")})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    sup = superseded_file(tmp_path / "SUPERSEDED", "m@s1\to15-new\trepaired patch")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(new)])
    out = capsys.readouterr().out
    assert code == 1
    assert "PROBLEM SUPERSEDED names no row: m@s1 at o15-new" in out


def test_a_superseded_row_with_no_other_judged_row_is_a_mismatch(tmp_path: Path, capsys) -> None:
    old = batch_with_id(tmp_path / "matrix-l1-1948", "o15-old",
                        {"reference@s0": results(), "m@s0": results("limit")})
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    sup = superseded_file(tmp_path / "SUPERSEDED", "m@s0\to15-old\trepaired patch")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(old)])
    out = capsys.readouterr().out
    assert code == 1
    assert "m: mismatch" in out
    assert "superseded and not flown again at s0" in out


@pytest.mark.parametrize("label", ["reference@s0", "starter@s0", "m@s0-again"])
def test_reference_starter_and_pair_rows_cannot_be_superseded(label: str) -> None:
    with pytest.raises(MatrixError, match="cannot be superseded"):
        matrix.parse_superseded(f"{label}\to15-old\trepaired patch\n")


def test_a_forbidden_superseded_row_is_a_usage_error(tmp_path: Path, capsys) -> None:
    expected = tmp_path / "EXPECTED"
    expected.write_text("host-suite: native-tests\nm: always=limit sometimes=-\n")
    sup = superseded_file(tmp_path / "SUPERSEDED", "reference@s0\to15-old\trepaired patch")
    code = main(["compare", "--expected", str(expected), "--superseded", str(sup), str(tmp_path)])
    assert code == 2
    assert "cannot be superseded" in capsys.readouterr().err


def test_compare_help_names_the_superseded_file(capsys) -> None:
    with pytest.raises(SystemExit) as done:
        main(["compare", "--help"])
    assert done.value.code == 0
    assert "SUPERSEDED" in capsys.readouterr().out


# --- prepare

def runner():
    spec = importlib.util.spec_from_file_location("lab_batch_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PATCH = "--- a/src/a.c\n+++ b/src/a.c\n@@ -1 +1 @@\n-one\n+two\n"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for rel, text in {"ref/CMakeLists.txt": "", "ref/src/a.c": "one\n", "ref/src/b.c": "b\n",
                      "ref/build/junk": "", "ref/.git-credentials": "secret",
                      "starter/CMakeLists.txt": "", "starter/src/a.c": "one\n",
                      "patches/m.patch": PATCH, "patches/short_x.patch": PATCH}.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    return tmp_path


def test_prepared_rows_rebuild_every_tree(tree: Path) -> None:
    # Inside a repository `git apply` would resolve paths from its root and skip them all.
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    pack = tree / "pack"
    count = matrix.prepare(tree / "ref", tree / "patches", pack, ["p0:PHASE=0", "p1:PHASE=131 X=1"],
                           bases=[f"short_*={tree / 'starter'}"], trees=[f"starter={tree / 'starter'}"])
    assert count == 8
    assert not list(pack.rglob(".git-credentials")) and not list(pack.rglob("junk"))
    assert [p.name for p in (pack / "overlay/m").rglob("*") if p.is_file()] == ["a.c"]
    lab = runner()
    rows = {r.label: r for r in lab.parse_rows((pack / "ROWS.tsv").read_text(), pack)}
    assert set(rows) == {f"{m}@{s}" for m in ("reference", "m", "short_x", "starter") for s in ("p0", "p1")}
    assert rows["m@p1"].env == {"PHASE": "131", "X": "1"}

    def files(label: str) -> dict[str, str]:
        lab.install_firmware(pack, rows[label], tree / "fw")
        return {str(p.relative_to(tree / "fw")): p.read_text() for p in (tree / "fw").rglob("*") if p.is_file()}

    assert files("m@p0") == {"CMakeLists.txt": "", "src/a.c": "two\n", "src/b.c": "b\n"}
    assert files("short_x@p0") == {"CMakeLists.txt": "", "src/a.c": "two\n"}
    assert files("starter@p0") == {"CMakeLists.txt": "", "src/a.c": "one\n"}  # b.c is deleted
    assert files("reference@p0") == {"CMakeLists.txt": "", "src/a.c": "one\n", "src/b.c": "b\n"}


def test_a_patch_that_does_not_apply_or_changes_nothing_is_refused(tree: Path) -> None:
    (tree / "patches/m.patch").write_text(PATCH.replace("-one", "-other"))
    with pytest.raises(MatrixError, match="m.patch does not apply"):
        matrix.prepare(tree / "ref", tree / "patches", tree / "p1", [])
    with pytest.raises(MatrixError, match="same changes nothing"):
        matrix.prepare(tree / "ref", None, tree / "p2", [], trees=[f"same={tree / 'ref'}"])
    with pytest.raises(MatrixError, match="not empty"):
        matrix.prepare(tree / "ref", None, tree / "p1", [])


def test_strip_and_only(tree: Path) -> None:
    (tree / "patches/deep.patch").write_text(PATCH.replace("a/src", "a/reference/firmware/src")
                                             .replace("b/src", "b/reference/firmware/src"))
    assert matrix.prepare(tree / "ref", tree / "patches", tree / "p", [], strip=3, only=["deep"]) == 2
    assert (tree / "p/overlay/deep/src/a.c").read_text() == "two\n"
    with pytest.raises(MatrixError, match="names no mutant: nope"):
        matrix.prepare(tree / "ref", tree / "patches", tree / "q", [], only=["nope"])


def test_command_line_reports_mistakes_with_exit_code_2(tmp_path: Path, capsys) -> None:
    (tmp_path / "EXPECTED").write_text("m: always=x sometimes=-\n")
    assert main(["compare", "--expected", str(tmp_path / "EXPECTED"), str(tmp_path / "none")]) == 2
    assert "no directory" in capsys.readouterr().err


# --- a stage that only some rows run (QuakeNet's audit, 26 December)

def stage_off(doc: dict, check: str) -> dict:
    """The same results with `check` reported as the stage this run does not have."""
    for entry in doc["checks"]:
        if entry["id"] == check:
            entry.update(passed=None, not_run=True, stage_off=True)
    return doc


def test_a_check_whose_stage_a_row_does_not_run_did_not_pass_there(tmp_path: Path) -> None:
    """The control row has no audit stage, the audit row fails it: that is what `always=` asks."""
    comparison = judge(tmp_path, "always=limit,rate sometimes=- class=red-team",
                       stage_off(results("limit"), "rate"), results("limit,rate"))
    row = next(r for r in comparison.rows if r.mutant == "m")
    assert row.klass == "red-team", row.problems


def test_a_check_no_row_runs_is_named(tmp_path: Path) -> None:
    """If every row has the stage off, nothing shows the check can stop the firmware."""
    comparison = judge(tmp_path, "always=limit,rate sometimes=- class=red-team",
                       stage_off(results("limit"), "rate"), stage_off(results("limit"), "rate"))
    row = next(r for r in comparison.rows if r.mutant == "m")
    assert row.klass == "mismatch"
    assert "no row runs the stage of: rate" in row.problems


def test_a_null_check_without_stage_off_is_still_void(tmp_path: Path) -> None:
    doc = results("limit")
    doc["checks"][2].update(passed=None)
    comparison = judge(tmp_path, "always=limit sometimes=-", doc, results("limit"))
    row = next(r for r in comparison.rows if r.mutant == "m")
    assert any("void" in problem for problem in row.problems), row.problems


def test_a_bare_pod_name_is_not_a_batch_name(tmp_path: Path) -> None:
    """A pod p1 of a batch is cited by its run_id or the batch forms, not as bare p1."""
    root = tmp_path / "matrix-l1-1948"
    root.mkdir()
    (root / "ROWS.tsv").write_text("# label\ttree\tenvironment\nreference@s0\tbase\t\n")
    pod = batch_with_id(root / "p1", "o15-matrix-l1-1948-p1",
                        {"reference@s0": results(), "m@s0": results()})
    names = matrix.batch_names(pod)
    assert "p1" not in names
    assert {"o15-matrix-l1-1948-p1", "matrix-l1-1948", "matrix-l1-1948/p1", "matrix-l1-1948-p1"} <= names
