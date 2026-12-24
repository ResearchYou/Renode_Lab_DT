"""The mutant set is complete and consistent; which checks each mutant fails is host_twin.py --mutations."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin

PATCHES = sorted(host_twin.MUTATIONS.glob("*.patch"))
RUN_MUTATIONS = host_twin.TRUSTED / "tools/run_mutations.sh"


def expected() -> dict[str, tuple[set[str], set[str]]]:
    table = {}
    for raw in (host_twin.MUTATIONS / "EXPECTED").read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            name, always, sometimes = line.split()
            table[name.rstrip(":")] = tuple(
                set(field.split("=", 1)[1].split(",")) - {"-"} for field in (always, sometimes))
    return table


def all_checks() -> set[str]:
    lines = (host_twin.ROOT / "scenario.yaml").read_text().split("\nchecks:\n")[1].splitlines()
    ids = []
    for line in lines:
        if not line.startswith("  - "):
            break
        ids.append(line[4:].strip())
    return set(ids)


def test_expected_names_every_patch_and_only_known_checks() -> None:
    table = expected()
    assert set(table) == {patch.stem for patch in PATCHES}
    assert set().union(*(always | sometimes for always, sometimes in table.values())) <= all_checks()


def test_every_check_has_a_mutant_that_fails_it_at_every_phase() -> None:
    # trusted-inputs is about the build, not the firmware: trusted/tools/tests/test_build_plc.py
    assert all_checks() - set().union(*(always for always, _ in expected().values())) == {"trusted-inputs"}


@pytest.mark.parametrize("patch", PATCHES, ids=lambda patch: patch.stem)
def test_patch_applies_to_its_base(patch: Path, tmp_path: Path) -> None:
    shutil.copytree(host_twin.base_tree(patch.stem), tmp_path / "fw")
    subprocess.run(["git", "apply", str(patch)], cwd=tmp_path / "fw", check=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(tmp_path)})


def test_compare_reports_a_void_run_as_missing(tmp_path: Path) -> None:
    for name, (always, _) in expected().items():
        for phase in (0, 83, 149, 211):
            out = tmp_path / f"aql16-p{phase}-{name}" / "output" / "output"
            out.mkdir(parents=True)
            checks = [{"id": check, "passed": check not in always} for check in all_checks()]
            (out / "results.json").write_text(json.dumps({"checks": checks}))

    def compare() -> subprocess.CompletedProcess:
        return subprocess.run(["sh", str(RUN_MUTATIONS), "compare", str(tmp_path)], capture_output=True, text=True)

    assert compare().returncode == 0
    void = tmp_path / "aql16-p83-dose_constant/output/output/results.json"
    void.write_text(json.dumps({"void": True, "checks": []}))
    result = compare()
    assert result.returncode == 1 and "MISSING dose_constant: phases [83]" in result.stdout
