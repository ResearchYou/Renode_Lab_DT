"""The three levels: what is given, what is open, how large each is, and that the documents agree."""

import difflib
import re
import subprocess
import sys
from pathlib import Path

import mutants
import pytest
import validate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "docs" / "tools"))
import check_no_leak  # noqa: E402
import render_statement  # noqa: E402

OPEN = {1: "control", 2: "health", 3: "fusion"}
REFERENCE = ROOT / "reference" / "firmware"
yaml = pytest.importorskip("yaml")


def text(path):
    return Path(path).read_text().splitlines()


@pytest.mark.parametrize("level", OPEN)
def test_a_level_opens_one_module_and_gives_the_reference_for_the_others(level, tmp_path):
    tree = mutants.starter(level, tmp_path / "tree")
    for module in OPEN.values():
        if module == OPEN[level]:
            assert text(tree / f"src/{module}.c") == text(ROOT / "firmware" / f"src/{module}.c")
        else:
            assert text(tree / f"src/{module}.c") == mutants.given_source(level, f"{module}.c").splitlines()


@pytest.mark.parametrize("level", OPEN)
def test_a_level_keeps_what_earlier_levels_asked_for_and_gives_nothing_of_its_own(level, tmp_path):
    """The rule of the levels (scenario.yaml), checked on what the image build really copies."""
    tree = mutants.starter(level, tmp_path / "tree")
    for earlier in range(1, level):
        name = f"{OPEN[earlier]}.c"
        assert text(tree / f"src/{name}") == mutants.given_source(level, name).splitlines()
    own = f"src/{OPEN[level]}.c"
    solved = {line.strip() for line in text(REFERENCE / own)} - {line.strip() for line in text(ROOT / "firmware" / own)}
    assert len(solved) >= 30 and not solved & {line.strip() for line in text(tree / own)}
    rule = " ".join((ROOT / "scenario.yaml").read_text().replace("#", " ").split())
    assert "the starter of level n holds the reference of every module opened at an earlier level" in rule


@pytest.mark.parametrize("level", OPEN)
def test_a_level_is_at_most_250_typed_lines(level):
    name = f"src/{OPEN[level]}.c"
    typed = [line for line in difflib.ndiff(text(ROOT / "firmware" / name), text(REFERENCE / name))
             if line.startswith("+ ") and line[2:].strip()]
    assert 40 < len(typed) <= 250


def test_level_4_does_not_exist(tmp_path):
    with pytest.raises(ValueError, match="no level 4"):
        mutants.starter(4, tmp_path / "tree")


def test_the_scenario_file_agrees_with_the_validator():
    doc = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    assert doc["baseline"] == validate.LEVEL_BASELINE
    assert doc["checks"] == validate.CHECK_ORDER
    assert set(doc["levels"]) == set(OPEN) and doc["default_level"] == 1
    assert "ARG QUAD_LEVEL=1" in (ROOT / "docker/Dockerfile").read_text()


@pytest.mark.parametrize("level", OPEN)
def test_the_baseline_is_what_a_graded_starter_run_passes(level, tmp_path, monkeypatch):
    """A graded run of the untouched starter ends at its red host suite: no flight is flown.

    This uses the present validator, starter tree and host suite rather than a stored
    results.json, so it cannot go stale when a check or the starter changes: it fails if the
    baseline stops being exactly the checks a red-suite graded run passes at this level."""
    import json

    tree = mutants.starter(level, tmp_path / "tree")
    work = tmp_path / "work"
    work.mkdir()
    rows = mutants.host_suite(tree, work, seed=1)
    assert any(not row["ok"] for row in rows), "the starter's host suite is green: there is no red stop"
    run_dir, out = tmp_path / "run", tmp_path / "out"
    run_dir.mkdir()
    (run_dir / "build.rc").write_text("0\n")
    (run_dir / "build.log").write_text("built the starter\n")
    (run_dir / "suite.json").write_text(json.dumps({"seed": 1, "checks": rows}))
    monkeypatch.setenv("QUAD_LEVEL", str(level))
    code = validate.write_results(run_dir, out)
    doc = json.loads((out / "results.json").read_text())
    passed = [row["id"] for row in doc["checks"] if row["passed"] is True]
    assert code == 1 and doc["verdict"] == "fail"
    assert passed == validate.LEVEL_BASELINE[level]
    checks = {row["id"]: row for row in doc["checks"]}
    assert checks["native-tests"]["passed"] is False and not (run_dir / "flight1").exists()
    assert sum(1 for row in doc["checks"] if row.get("not_run")) == len(validate.CHECKS) - 3
    assert not any(path.name.startswith("flight") for path in run_dir.iterdir())


def test_the_statements_are_rendered_from_the_template():
    for path, rendered in render_statement.files().items():
        assert path.read_text() == rendered, f"{path}: run docs/tools/render_statement.py"


def test_the_statement_states_every_check_with_its_points():
    rows = dict(re.findall(r"^\| `([a-z-]+)` \| (\d) \|", render_statement.render(1), re.M))
    assert rows == {cid: str(weight) for cid, (_group, weight, _title) in validate.CHECKS.items()}


@pytest.mark.parametrize("level", OPEN)
def test_a_statement_speaks_of_its_own_module_only(level):
    statement = render_statement.render(level)
    assert f"**You write `firmware/src/{OPEN[level]}.c`**" in statement
    assert not re.search(r"^\[\d+\]", statement, re.M)
    for other in set(OPEN.values()) - {OPEN[level]}:
        assert f"### `firmware/src/{other}.c`" not in statement


def test_the_statement_says_the_run_limit_the_reset_and_the_jump():
    limit = ("A flight that uses them up fails when your firmware used them up: less than a quarter of the 60 s was "
             "done, the processor was awake for more than half of the time, or the flight got stuck late in a loop "
             "that never sleeps, for example one of resets. Otherwise the lab repeats the run and nobody is blamed.")
    jump = ("A run also ends at once, and fails, when your code jumps to an address where the chip has neither "
            "RAM nor flash; the report names the address.")
    for level in OPEN:
        statement = render_statement.render(level)
        assert limit in statement and jump in statement
        assert "reach 60 s within 120 s of processor time each." in statement
        assert ("A reset of the chip restarts your firmware from flash and keeps its RAM; the flight goes on."
                in statement)
        assert "A step that never returns does not end the run" in statement


def test_no_reference_line_is_in_the_documents_or_the_starter(capsys):
    assert check_no_leak.main() == 0, capsys.readouterr().out


def sample_suite(tree, tmp_path):
    exe = tmp_path / "sample"
    tests = Path(tree) / "tests" if (Path(tree) / "tests").is_dir() else ROOT / "firmware/tests"   # a level's own copy
    subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'firmware/include'}", "-o", str(exe),
                    *(f"{tree}/src/{m}.c" for m in OPEN.values()), str(tests / "test_main.c"),
                    str(tests / "test_sample.c"), "-lm"], check=True)
    return subprocess.run([str(exe)], capture_output=True, text=True).stdout


def test_the_sample_suite_passes_with_the_reference(tmp_path):
    out = sample_suite(REFERENCE, tmp_path)
    assert "SUMMARY pass=28 fail=0" in out, out


@pytest.mark.parametrize("level", OPEN)
def test_the_sample_suite_shows_what_a_level_has_to_do(level, tmp_path):
    out = sample_suite(mutants.starter(level, tmp_path / "tree"), tmp_path)
    assert out.count("FAIL ") == {1: 4, 2: 5, 3: 9}[level], out  # the numbers hint 1 gives
    checks = 28 if level == 2 else 26   # levels 1 and 3 are given a health.c without the jump detector
    assert out.count("PASS ") + out.count("FAIL ") == checks, out
    assert f"It has {checks} checks" in (ROOT / "ide" / "problem" / f"problem-l{level}.md").read_text()


def test_the_sample_suite_sees_windup(tmp_path):
    assert "FAIL  the throttle leaves its limit" in sample_suite(mutants.make("no_antiwindup", tmp_path / "tree"), tmp_path)


def test_the_build_context_has_no_attack_mutant_or_accepted_solution():
    assert {"redteam/", "accepted/", "trusted/mutations/"} <= set(text(ROOT / ".dockerignore"))
