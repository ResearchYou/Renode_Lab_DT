"""The mutation set is whole: every patch applies to the reference and has its row in EXPECTED."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_phase import load_gen_resc

REPO = Path(__file__).resolve().parents[3]
MUTATIONS = REPO / "trusted/mutations"
sys.path.insert(0, str(REPO / "trusted/tools"))
import check_bms  # noqa: E402

ROW = re.compile(r"^(\w+): always=(\S+) sometimes=(\S+)", re.M)
ROWS = {name: (always, sometimes) for name, always, sometimes in ROW.findall((MUTATIONS / "EXPECTED").read_text())}
ACCEPTED = REPO / "accepted"
RED_TEAM = {"lazy_target", "replay_table", "read_harness", "leave_process", "link_log"}


def ids(cell: str) -> list[str]:
    return [] if cell == "-" else cell.split(",")


def test_every_patch_has_its_row() -> None:
    assert set(ROWS) == {p.stem for p in MUTATIONS.glob("*.patch")} | RED_TEAM


def test_rows_name_real_checks_and_nothing_survives() -> None:
    known = {"run-completes"} | {name for name, _fn in check_bms.CHECKS + check_bms.PHYSICS_CHECKS}
    assert {c for row in ROWS.values() for cell in row for c in ids(cell)} == known, "a check no mutant fails"
    assert {name for name, (always, _s) in ROWS.items() if not ids(always)} == set()


def test_every_accepted_design_has_a_pass_row() -> None:
    text = (MUTATIONS / "EXPECTED").read_text()
    assert set(re.findall(r"^(\w+): pass", text, re.M)) == {p.stem for p in ACCEPTED.glob("*.patch")}


@pytest.mark.parametrize("patch", sorted([*MUTATIONS.glob("*.patch"), *ACCEPTED.glob("*.patch")]), ids=lambda p: p.stem)
def test_patch_applies_to_the_reference(patch: Path, tmp_path: Path) -> None:
    if shutil.which("patch") is None:
        pytest.skip("no patch on this host")
    shutil.copytree(REPO / "reference/firmware", tmp_path / "fw")
    done = subprocess.run(["patch", "-s", "-p1", "-F0"], stdin=patch.open(), cwd=tmp_path / "fw",
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_pack_builds_the_sandbox_probes_on_the_starter(tmp_path: Path, level: int) -> None:
    """EXPECTED for them is what the starter of that level fails: one more passing check is an escape."""
    load_gen_resc()  # finds the host labkit tree
    import lab_results

    labkit = str(Path(sys.modules["labkit"].__file__).parents[1])
    done = subprocess.run(["sh", REPO / "trusted/tools/run_mutations.sh", "prepare", str(level), tmp_path / "pack", "7", "8"],
                          env=dict(os.environ, LABKIT_PATH=labkit), capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    rows = (tmp_path / "pack/ROWS.tsv").read_text()
    assert "leave_process@s7" in rows and "replay_table@s8\t" in rows and "BMS_SEED=8 BMS_MATRIX=1" in rows
    refs = [line.split("\t") for line in rows.splitlines() if line.startswith("reference@")]
    assert ["reference@s7-again", refs[0][1], refs[0][2]] in refs, "nothing shows that two runs leave the same evidence"
    assert [r[0] for r in refs if r[0].startswith("reference@s10")] == [f"reference@s{n}" for n in range(101, 107)]
    assert all(r[2] == f"BMS_SEED={r[0].split('@s')[1].split('-')[0]} BMS_MATRIX=1" for r in refs)
    probe = next(line for line in rows.splitlines() if line.startswith("read_harness@s7"))
    base = tmp_path / "pack" / re.search(r"base=(\w+) ", probe)[1]
    assert base.name != "base" and any("The starter" in f.read_text() for f in base.glob("src/*.c"))
    text = (MUTATIONS / "EXPECTED").read_text().split(f"[level {level}]")[1].split("[level")[0]
    failing = set(lab_results.CHECKS) - set(lab_results.STARTER_BASELINE[level])
    found = ROW.findall(text)
    assert [name for name, *_ in found] == ["read_harness", "leave_process", "link_log"]
    assert all(set(ids(always)) == failing for _name, always, _some in found)
