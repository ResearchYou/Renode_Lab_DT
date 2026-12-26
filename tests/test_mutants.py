"""The wrong gateways of SPEC section 6 rows 1 to 28: patches, EXPECTED and three named checks."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import cg_checks
import mutant_tree
import twin_run

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "trusted" / "mutations"


def expected_rows():
    rows = {}
    for line in (MUTATIONS / "EXPECTED").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rows[line.split()[0]] = line
    return rows


ROWS = expected_rows()
PATCHES = {p.stem for p in MUTATIONS.glob("*.patch")}


@pytest.fixture(scope="session")
def mutant_binaries(tmp_path_factory):
    cache = tmp_path_factory.mktemp("mutant-build")
    trees = tmp_path_factory.mktemp("mutant-trees")
    out = {}
    for name in sorted(PATCHES):
        tree = trees / name
        assert mutant_tree.main([name, str(tree)]) == 0, name
        out[name] = twin_run.build(tree, cache)
    return out


def test_every_patch_applies_and_builds_in_the_twin(mutant_binaries):
    assert set(mutant_binaries) == PATCHES
    assert all(binary.is_file() for binary in mutant_binaries.values())


def test_expected_has_one_line_per_patch_and_only_checks_that_exist():
    assert set(ROWS) == PATCHES
    checks = set(cg_checks.CHECKS)
    for name, line in ROWS.items():
        values = {}
        for key in ("base", "always", "sometimes"):
            m = re.search(rf"(?:^| ){key}=(\S+)", line)
            assert m, (name, key)
            values[key] = m.group(1)
        assert values["base"] in ("poll_200", "threads_450"), name
        for key in ("always", "sometimes"):
            named = set() if values[key] in ("", "none") else set(values[key].split(","))
            assert named <= checks, (name, key, named - checks)
        assert re.search(r"(?:^| )note=\S", line), name


@pytest.mark.parametrize("name,check", [
    ("unit_fixed_in_answer", "mbap"),
    ("one_client", "two-clients"),
    ("no_silence", "bus-timing"),
])
def test_mutant_fails_its_named_check_at_seed_1(mutant_binaries, tmp_path, name, check):
    out = tmp_path / name
    assert twin_run.run(mutant_binaries[name], 1, 1, out) == []
    verdicts = cg_checks.judge(out, 1)
    failed = {k for k, v in verdicts.items() if v.status == "fail"}
    assert check in failed, {k: verdicts[k] for k in failed}

def test_read_cache_1s_fails_own_answer_and_rtu_request_seed_1(mutant_binaries, tmp_path):
    out = tmp_path / "read_cache_1s"
    assert twin_run.run(mutant_binaries["read_cache_1s"], 1, 1, out) == []
    verdicts = cg_checks.judge(out, 1)
    failed = {k for k, v in verdicts.items() if v.status == "fail"}
    assert {"own-answer", "rtu-request"} <= failed, {k: verdicts[k] for k in failed}
