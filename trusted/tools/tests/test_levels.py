"""The four levels: each starter is the reference with only that level's modules open, the
statements come from one source, and the image keeps exactly one level."""

from __future__ import annotations

import difflib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import validate  # noqa: E402

REFERENCE = ROOT / "reference" / "firmware"
ASKED = {
    1: {"twohand.c", "valvemon.c", "crossmon.c"},
    2: {"pg_codec.c", "supervision.c"},
    3: {"inputs.c", "scan.c"},
    4: {"stroke.c"},
}
MAX_TYPED_LINES = 250
SELECT = ROOT / "docker" / "scripts" / "select_level.sh"


def typed_lines(start: str, end: str) -> int:
    """Lines somebody types to get from start to end: blank lines and comments are free."""
    def code(text: str) -> list[str]:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        return [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    diff = difflib.unified_diff(code(start), code(end), lineterm="", n=0)
    return sum(1 for x in diff if x.startswith("+") and not x.startswith("+++"))


def test_every_module_is_written_once() -> None:
    asked = [m for mods in ASKED.values() for m in mods]
    modules = {p.name for p in (REFERENCE / "src").glob("*.c")} - {"main.c"}
    assert sorted(asked) == sorted(modules)


@pytest.mark.parametrize("level", ASKED)
def test_starter_is_the_reference_with_only_its_modules_open(level: int) -> None:
    starter = ROOT / f"firmware_l{level}"
    ref = {p.relative_to(REFERENCE) for p in REFERENCE.rglob("*")
           if p.is_file() and p.suffix in (".c", ".h", ".conf", ".overlay", ".txt")
           and "tests" not in p.parts}
    assert ref
    total = 0
    for rel in sorted(ref):
        a, b = (starter / rel).read_text(), (REFERENCE / rel).read_text()
        if rel.name in ASKED[level]:
            assert "TODO" in a, rel
            total += typed_lines(a, b)
        else:
            assert a == b, f"level {level}: {rel} is not the reference's"
    assert 100 <= total <= MAX_TYPED_LINES, (level, total)


@pytest.mark.parametrize("name", ["pressguard.h", "crossmon.h", "inputs.h", "pg_codec.h",
                                  "scan.h", "stroke.h", "supervision.h", "twohand.h",
                                  "valvemon.h"])
def test_the_graders_headers_are_the_starters(name: str) -> None:
    want = (ROOT / "trusted" / "native" / "include" / name).read_text()
    sub = "include" if name == "pressguard.h" else "src"
    for tree in ["firmware", *(f"firmware_l{n}" for n in ASKED), "reference/firmware"]:
        assert (ROOT / tree / sub / name).read_text() == want, tree


def sample_suite(firmware: Path, tmp_path: Path) -> tuple[int, int]:
    tree = tmp_path / "fw"
    shutil.copytree(firmware, tree)
    (tree / "tests" / "test_sample").unlink(missing_ok=True)
    subprocess.run(["make", "-s"], cwd=tree / "tests", check=True)
    out = subprocess.run(["./test_sample"], cwd=tree / "tests", capture_output=True, text=True,
                         timeout=60).stdout
    m = re.search(r"^SUMMARY pass=(\d+) fail=(\d+)$", out, re.M)
    assert m, out
    return int(m.group(1)), int(m.group(2))


@pytest.mark.parametrize("level", ASKED)
def test_starter_compiles_without_warnings_and_has_work_left(level: int, tmp_path: Path) -> None:
    passed, failed = sample_suite(ROOT / f"firmware_l{level}", tmp_path)
    assert passed + failed == 24
    assert failed >= 5


def test_reference_passes_the_sample_suite(tmp_path: Path) -> None:
    assert sample_suite(REFERENCE, tmp_path) == (24, 0)


def test_statements_are_up_to_date() -> None:
    run = subprocess.run([sys.executable, str(ROOT / "tools" / "statement" / "build.py"),
                          "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout


@pytest.mark.parametrize("level", ASKED)
def test_the_statement_names_the_asked_modules_and_the_baseline(level: int) -> None:
    text = (ROOT / "ide" / "problem" / f"problem-l{level}.md").read_text()
    assert f"**This is level {level}.**" in text
    todo = text[text.index("## Your TODOs"):text.index("### Given modules")]
    given = text[text.index("### Given modules"):text.index("## Faults the plan injects")]
    assert set(re.findall(r"`firmware/src/(\w+\.c)`", todo)) == ASKED[level]
    assert not set(re.findall(r"`firmware/src/(\w+\.c)`", given)) & ASKED[level]
    intro = text[:text.index("A metal shop")]
    named = {c for c in [*validate.CHECK_ORDER, "run-completes"] if f"`{c}`" in intro}
    assert named == set(validate.LEVEL_BASELINE[level])


def test_scenario_yaml_has_the_validators_baselines() -> None:
    text = (ROOT / "scenario.yaml").read_text()
    block = text[text.index("\nbaseline:"):]
    found = {int(n): [x.strip() for x in ids.split(",")]
             for n, ids in re.findall(r"^  (\d): \[(.*)\]$", block, re.M)}
    assert found == validate.LEVEL_BASELINE


def workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    ws.mkdir()
    for level in ASKED:
        shutil.copytree(ROOT / f"firmware_l{level}", ws / f"firmware_l{level}")
    shutil.copytree(ROOT / "ide" / "problem", ws / "problem_seed")
    return ws


@pytest.mark.parametrize("level", ASKED)
def test_the_image_keeps_one_level(level: int, tmp_path: Path) -> None:
    ws = workspace(tmp_path)
    subprocess.run(["bash", str(SELECT), str(ws), str(level)], check=True)
    assert sorted(p.name for p in ws.iterdir()) == ["firmware", "firmware_seed", "problem_seed"]
    for name in ("firmware", "firmware_seed"):
        for src in (ROOT / f"firmware_l{level}" / "src").glob("*.c"):
            assert (ws / name / "src" / src.name).read_text() == src.read_text()
    assert sorted(p.name for p in (ws / "problem_seed").glob("*.md")) == ["LEVEL.md", "problem.md"]
    assert (ws / "problem_seed" / "problem.md").read_text() == \
        (ROOT / "ide" / "problem" / f"problem-l{level}.md").read_text()
    assert f"level {level} of 4" in (ws / "problem_seed" / "LEVEL.md").read_text()


def test_an_unknown_level_stops_the_image_build(tmp_path: Path) -> None:
    ws = workspace(tmp_path)
    run = subprocess.run(["bash", str(SELECT), str(ws), "5"], capture_output=True, text=True)
    assert run.returncode == 1
    assert "PG_LEVEL must be" in run.stderr
    assert (ws / "firmware_l1").is_dir()


@pytest.mark.parametrize("level", ASKED)
def test_the_hidden_suite_runs_at_every_level(level: int, tmp_path: Path) -> None:
    total = {1: "31"}.get(level, "167")
    subprocess.run(["bash", str(ROOT / "trusted" / "native" / "run_native.sh"), str(REFERENCE),
                    str(tmp_path)], check=True, env={"PATH": "/usr/bin:/bin",
                                                     "PG_LEVEL": str(level)})
    log = (tmp_path / "native_suite.log").read_text()
    assert log.startswith(f"NATIVE_SUITE passed={total} failed=0 rc=0"), log


def test_the_ide_opens_the_same_level_as_the_run_image() -> None:
    """It gave every level the eight-stub tree in firmware/, which is no level's starter."""
    pick, final = (ROOT / "docker/Dockerfile.ide").read_text().split("\nFROM codercom/code-server:4.95.3\n")
    assert 'select_level.sh /level "${PG_LEVEL}"' in pick and " firmware/ " not in pick
    # a starter of level 2 to 4 holds the finished modules below it: no other level in a layer of the image
    assert "firmware_l" not in final and "COPY ide/problem" not in final and final.count("--from=pick /level/") == 2
    compose = (ROOT / "docker-compose.yml").read_text()
    assert compose.count("PG_LEVEL: ${PG_LEVEL:-2}") == compose.count("dockerfile: docker/Dockerfile")
