"""EXPECTED against the host twin: every mutant that it can run fails what EXPECTED says.

Mutants of main.c need Renode; for them only that the patch applies is tested.
"""
from concurrent.futures import ThreadPoolExecutor

import host_matrix
import pytest
from conftest import ROOT
from labkit import matrix

PATCHES = host_matrix.sources()  # with the red-team firmwares
SEEDS = [21, 22]
# Rows of levels 2 and 3 that hold what vg09 measured (seeds 101, 202, then 303), not what the twin gives: Renode
# fails more checks there, and the twin has no receive FIFO of the trusted nodes to lose frames in. For them the
# twin must fail nothing that the row does not name, and the row must say in its note that it was measured.
MEASURED = {"timeout_35ms", "isotp_wait_goes_on", "isotp_overflow_goes_on", "isotp_stmin_us_ignored", "edges_forged"}


@pytest.mark.parametrize("level", [1, 2, 3])
def test_expected(level, tmp_path):
    expected = matrix.parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(level)).mutants
    assert set(expected) == set(PATCHES) | {"reference", "starter"}
    names = [name for name in PATCHES if expected[name].declared != "not-applicable"]
    block = (ROOT / "trusted/mutations/EXPECTED").read_text().split(f"[level {level}]")[1].split("[level ")[0]
    raw = {line.split(":")[0]: line for line in block.splitlines() if ":" in line}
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
            measured = level > 1 and name in MEASURED
            if measured and "not predicted" not in raw[name]:
                wrong.append(f"{name}: a measured row has to say so in its note")
            if not (measured or want.always <= always) or not always | sometimes <= want.always | want.sometimes:
                wrong.append(f"{text} (EXPECTED: {sorted(want.always)} {sorted(want.sometimes)})")
        assert want.declared == "solution" or want.always - {"native-tests"}, f"{name} is killed by no run check"
    assert not wrong
