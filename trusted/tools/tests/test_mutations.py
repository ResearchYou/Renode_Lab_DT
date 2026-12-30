"""Every mutant applies strictly to its base and has a row of EXPECTED per level."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "trusted/tools"))
sys.path.insert(0, str(ROOT / "trusted/native"))
import validate  # noqa: E402
from labkit.matrix import SOLUTION, parse_expected  # noqa: E402

MUT = ROOT / "trusted/tests/mutations"
NAMES = {p.stem for p in MUT.glob("*.patch")}
EXPECTED = (MUT / "EXPECTED").read_text()
MODULES = {"twohand.c", "valvemon.c", "crossmon.c"}  # what level 1 leaves open
RED = {f"redteam_{path.stem}" for path in (ROOT / "redteam").glob("*.patch")}
ACCEPTED = {path.stem for path in (ROOT / "accepted").glob("*.patch")}
EXTRA = {"starter"} | RED | ACCEPTED


@pytest.mark.parametrize("level", ["1", "2", "3", "4"])
def test_every_mutant_has_a_prediction(level: str) -> None:
    rows = parse_expected(EXPECTED, level).mutants
    assert set(rows) == NAMES | EXTRA
    for name, row in rows.items():
        assert row.always | row.sometimes <= {*validate.CHECK_ORDER, "run-completes"}, name
        if row.always == {"native-suite"}:
            assert row.note, f"{name}: say why no run check sees it"
        assert (name in ACCEPTED) == (row.declared == SOLUTION), name
        if row.declared != "red-team":
            assert (row.declared == "host-only") == (row.always == {"native-suite"}), name
    if level == "1":
        for name in NAMES:
            files = set(re.findall(r"^\+\+\+ \S+/(\w+\.c)", (MUT / f"{name}.patch").read_text(), re.M))
            assert (files <= MODULES) == (rows[name].declared != "not-applicable"), name
    starter = set(validate.CHECK_ORDER) - set(validate.LEVEL_BASELINE[int(level)])
    assert rows["starter"].always == starter


def test_levels_2_to_4_predict_the_same() -> None:
    assert len({EXPECTED.split(f"[level {n}]\n")[1].split("[level")[0].strip() for n in (2, 3, 4)}) == 1


def test_no_mutant_changes_a_file_the_grader_replaces() -> None:
    import suite

    given = {f"reference/firmware/{name}" for name in suite.APP}
    for path in [*MUT.glob("*.patch"), *(ROOT / "redteam").glob("*.patch"),
                 *(ROOT / "accepted").glob("*.patch")]:
        assert not given & set(re.findall(r"^\+\+\+ b/(\S+)", path.read_text(), re.M)), path.name


def test_a_target_only_mutant_exists_for_every_module() -> None:
    touched = set()
    for path in MUT.glob("arm_*.patch"):
        text = path.read_text()
        assert "defined(__arm__)" in text, path.name
        row = parse_expected(EXPECTED, "2").mutants[path.stem]
        assert row.always - {"native-suite"}, f"{path.name}: a run check has to see it as well"
        assert "native-suite" in row.always, path.name
        touched |= set(re.findall(r"^\+\+\+ \S+/(\w+\.c)", text, re.M))
    assert touched >= {"supervision.c", "inputs.c", "twohand.c", "stroke.c", "valvemon.c", "crossmon.c", "scan.c"}


@pytest.mark.parametrize("level", [1, 2])
def test_the_pack_for_lab_batch_builds(level: int, tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    subprocess.run(["bash", ROOT / "trusted/tests/run_mutations.sh", "pack", pack, str(level), "3,8"], check=True)
    rows = [ln.split("\t") for ln in (pack / "ROWS.tsv").read_text().splitlines() if not ln.startswith("#")]
    want = {n for n, r in parse_expected(EXPECTED, str(level)).mutants.items() if r.declared != "not-applicable"}
    assert {r[0] for r in rows} == {f"{n}@{s}" for n in want | {"reference"} for s in ("s3", "s8")} | {"reference@s3-again"}
    assert all("PG_KEEP_GOING=1" in r[2] for r in rows)
