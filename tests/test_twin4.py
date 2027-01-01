"""Level 4 on the native twin: reference, starter, mutants, other correct designs, red team.

As in test_twin.py, the twin predicts and a run in Renode decides. test_mock_host.py shows that
the twin and PowerCutBench.cs write the same log for the same firmware.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import judge4
import lab_results
import pytest
import sweep4
import twin
from judge import Void
from labkit import matrix

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests" / "mutations"
DESIGNS = sorted((ROOT / "tests" / "designs").glob("*.patch"))
SEEDS = (1, 2, 4294967295)
TABLE = matrix.parse_expected((MUTATIONS / "EXPECTED_L4").read_text()).mutants
# The twin has no processor budget: it cannot judge a firmware that fails run-completes.
CLOCK = {"l4_waits_13ms", "l4_never_answers"}     # nor a clock
EXPECTED = {n: (e.always, e.sometimes) for n, e in TABLE.items()
            if (e.always or e.sometimes) and e.always != {"run-completes"} and n not in CLOCK}


def failed(firmware: Path, seed: int, *, arm: bool = True) -> set[str]:
    return set(twin.failed(twin.verdicts4(firmware, seed, arm=arm)))


def patched(patch: Path, tmp: Path) -> Path:
    subprocess.run(["cp", "-R", str(ROOT / "reference"), str(tmp)], check=True)
    subprocess.run(["patch", "-s", "-p1", "-d", str(tmp), "-i", str(patch)], check=True)
    return tmp / "reference/firmware-l4"


@pytest.mark.parametrize("seed", SEEDS)
def test_reference_and_starter(seed):
    assert failed(ROOT / "reference/firmware-l4", seed) == set()
    assert failed(ROOT / "firmware-l4", seed) == {n.lower() for n in lab_results.LEVELS[4].starter_fails}


def test_the_level_4_starter_is_a_level_3_solution(tmp_path):
    assert twin.failed(twin.verdicts(ROOT / "firmware-l4", 1, arm=True)) == []


@pytest.mark.parametrize("patch", DESIGNS, ids=lambda p: p.stem)
def test_other_correct_designs_pass(patch, tmp_path):
    firmware = patched(patch, tmp_path)
    for seed in SEEDS:
        assert failed(firmware, seed) == set()


def test_every_mutant_has_an_expected_line():
    assert set(TABLE) == {"l4_determinism", "l4_waits_10ms"} | {p.stem for p in [*MUTATIONS.glob("l4_*.patch"), *DESIGNS]}
    assert set(TABLE) - set(EXPECTED) == {"l4_busy_after_done", "l4_jump_to_nowhere", "l4_determinism", "l4_waits_10ms"} | CLOCK | {p.stem for p in DESIGNS}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_mutant(name, tmp_path):
    subprocess.run([str(MUTATIONS / "apply.sh"), name, str(tmp_path)], check=True)
    always, sometimes = EXPECTED[name]
    assert always or sometimes, "a mutant that is caught on some seeds only is not caught"
    for seed in SEEDS:
        found = failed(tmp_path / "reference/firmware-l4", seed)
        assert found and always <= found <= always | sometimes


def test_the_arm_only_mutant_looks_right_on_the_host(tmp_path):
    assert failed(patched(MUTATIONS / "l4_arm_compact_at_boot.patch", tmp_path), 1, arm=False) == set()


def test_every_check_is_always_failed_by_a_mutant():
    assert {i for row in TABLE.values() for i in row.always} == {
        row["id"] for row in lab_results.LEVELS[4].rows()}


def test_the_reference_survives_cuts_the_script_does_not_make():
    assert sweep4.sweep(ROOT / "reference/firmware-l4") == (60, {})


def test_the_starter_does_not():
    tried, bad = sweep4.sweep(ROOT / "firmware-l4")
    assert len(bad) == tried


def session(tmp_path: Path) -> tuple[list, str]:
    rows = twin.ts4.build(1)
    exe = twin.build(ROOT / "reference/firmware-l4", tmp_path / "b", arm=True, host="twin_nor.c")
    return rows, twin.session4(exe, rows, tmp_path / "o")


def test_broken_evidence_is_void_and_not_a_fail(tmp_path):
    rows, log = session(tmp_path)
    lines = log.splitlines(keepends=True)
    power_on = next(i for i, line in enumerate(lines) if line.startswith("POWER_ON"))
    for text in ("", "".join(lines[1:]), "".join(lines[:power_on] + lines[power_on + 1:]),
                 log[:-20], log.replace("tag=TWICE", "tag=OTHER"), log.replace("OUT row=5 ", "OUT row=6 ")):
        with pytest.raises(Void):
            judge4.judge(rows, text)


def test_a_store_past_the_driver_is_seen(tmp_path):
    """The bench drops the word and logs it; the same store works on Renode's own flash."""
    subprocess.run(["cp", "-R", str(ROOT / "reference/firmware-l4"), str(tmp_path / "f")], check=True)
    main = tmp_path / "f/main.c"
    main.write_text(main.read_text().replace(
        "    active = other;\n", "    active = other;\n    *(volatile uint32_t *)0x0800BFFCUL = 0U;\n"))
    assert failed(tmp_path / "f", 1) == {"flash_program"}
