"""Level 2: the bus master is the task. Its starter fails, the reference and a second solution,
written from the statement alone, pass, on the host suite and on the twin."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin

sys.path.insert(0, str(host_twin.TRUSTED / "tools"))

ALT = host_twin.HERE / "level2_alt"
REFERENCE = host_twin.ROOT / "reference/firmware"
SOLUTIONS = {"reference": REFERENCE, "second solution": ALT, "by the hints": host_twin.ROOT / "accepted/by_the_hints",
             "last row first": host_twin.ROOT / "accepted/last_row_first",
             **{name: host_twin.ROOT / "accepted" / name for name in ("text_alone_a", "text_alone_b", "ends_of_the_pauses")}}
ALWAYS_FAILED = {"poll-coverage", "poll-period", "response-timeout", "corrupt-frame-rejected", "offline-detected",
                 "scada-mirror", "chlorine-band", "failsafe-dose", "alarm-word"}
SOMETIMES_FAILED = {"busy-retry", "interlock-invalid"}


@pytest.fixture(scope="module")
def bench():
    bench = host_twin.Bench()
    yield bench
    bench.close()


def solved(tmp_path: Path, overlay: Path) -> Path:
    """The level 2 starter with the two task files (and their headers) of a solution."""
    tree = host_twin.level2_tree(tmp_path / "fw")
    for name in ("transact.c", "transact.h", "sched.c", "sched.h"):
        source = overlay / "src" / name
        if source.is_file():
            (tree / "src" / name).write_text(source.read_text())
    return tree


@pytest.mark.parametrize("overlay", SOLUTIONS.values(), ids=SOLUTIONS)
@pytest.mark.parametrize("seed", [1, 47936370, 288545019, 1716087199])
def test_solution_passes_the_twin(bench: host_twin.Bench, tmp_path: Path, overlay: Path, seed: int) -> None:
    lines = bench.verdict(bench.plc(solved(tmp_path, overlay)), **host_twin.seeded(seed))
    assert host_twin.failed(lines) == set(), "\n".join(lines)


@pytest.mark.parametrize("overlay", SOLUTIONS.values(), ids=SOLUTIONS)
def test_solution_passes_the_host_suite(tmp_path: Path, overlay: Path) -> None:
    done = subprocess.run(["bash", str(solved(tmp_path, overlay) / "tests/run.sh")], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("name", ["waits_long", "waits_short"])
@pytest.mark.parametrize("seed", [1, 47936370, 288545019])
def test_both_ends_of_the_reply_wait_pass(bench: host_twin.Bench, tmp_path: Path, name: str, seed: int) -> None:
    """How long to wait for a reply is the design's choice: the reference at both ends of it."""
    plc = bench.plc(solved(tmp_path, REFERENCE), [host_twin.HERE / f"{name}.patch"])
    lines = bench.verdict(plc, **host_twin.seeded(seed))
    assert host_twin.failed(lines) == set(), "\n".join(lines)


@pytest.mark.parametrize("phase", [0, 83, 149, 211])
def test_starter_fails_what_the_statement_says(bench: host_twin.Bench, tmp_path: Path, phase: int) -> None:
    failed = host_twin.failed(bench.verdict(bench.plc(host_twin.level2_tree(tmp_path / "fw")), phase))
    assert ALWAYS_FAILED <= failed <= ALWAYS_FAILED | SOMETIMES_FAILED


def test_starter_fails_only_the_master_suite(tmp_path: Path) -> None:
    done = subprocess.run(["bash", str(host_twin.level2_tree(tmp_path / "fw") / "tests/run.sh")],
                          capture_output=True, text=True)
    assert done.returncode == 1
    assert "test_modbus: all pass" in done.stdout and "test_control: all pass" in done.stdout
    assert "FAIL test_silence" in done.stdout


def test_baseline_is_what_the_starter_passes() -> None:
    import lab_results

    everything = set(lab_results.STARTER_BASELINE) | {
        "level-band", "chlorine-band", "dose-response", "turbidity-interlock", "failsafe-dose", "alarm-word",
        "dose-clamp", "dose-antiwindup", "pump-overtemp", "level-invalid-hold", "interlock-invalid",
        "level-hysteresis"}
    assert set(lab_results.LEVEL2_BASELINE) == everything - ALWAYS_FAILED - SOMETIMES_FAILED


def test_the_statements_agree_where_they_say_the_same() -> None:
    first = (host_twin.ROOT / "ide/problem/problem.md").read_text()
    second = (host_twin.ROOT / "levels/2/problem/problem.md").read_text()

    def section(text: str, title: str) -> str:
        return text.split(f"\n## {title}\n")[1].split("\n## ")[0]

    def checks(text: str) -> set[str]:
        blocks = section(text, "The checks").split("\n- ")[1:]
        return {block.split("\n\n")[0].strip() for block in blocks}

    for title in ("Glossary", "The bus and the devices", "How to run and what you get"):
        assert section(first, title) == section(second, title), title
    assert checks(first) == checks(second) and len(checks(first)) == 30


def test_the_given_controller_is_the_reference_and_only_level_2_has_it() -> None:
    given = host_twin.ROOT / "levels/2/firmware/src/control.c"
    assert given.read_text() == (REFERENCE / "src/control.c").read_text()
    assert [path.name for path in (host_twin.ROOT / "levels/1").iterdir()] == ["LEVEL"]
