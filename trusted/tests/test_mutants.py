"""EXPECTED against the host twin: every mutant that it can run fails what EXPECTED says.

Mutants of main.c need Renode; for them only that the patch applies is tested.
"""
from concurrent.futures import ThreadPoolExecutor

import host_matrix
import pytest
from conftest import ROOT
from labkit import matrix

PATCHES = {path.stem: path for path in sorted((ROOT / "trusted/mutations").glob("*.patch"))}
SEEDS = [21, 22]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_expected(level, tmp_path):
    expected = matrix.parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(level)).mutants
    assert set(expected) == set(PATCHES) | {"reference", "starter"}
    names = [name for name in PATCHES if expected[name].declared != "not-applicable"]
    with ThreadPoolExecutor(3) as pool:
        rows = dict(zip(names, pool.map(lambda name: host_matrix.row(level, name, PATCHES[name], SEEDS), names)))
    wrong = []
    for name, text in rows.items():
        want = expected[name]
        if "does not apply" in text:
            wrong.append(text)
        elif "Renode only" in text:
            if ("native-tests" in text) != ("native-tests" in want.always):
                wrong.append(text)
        else:
            always, sometimes = (set(part.split("=")[1].split(",")) - {"-"} for part in text.split()[1:])
            if not want.always <= always or not always | sometimes <= want.always | want.sometimes:
                wrong.append(f"{text} (EXPECTED: {sorted(want.always)} {sorted(want.sometimes)})")
        assert want.always - {"native-tests"}, f"{name} is killed by no run check"
    assert not wrong
