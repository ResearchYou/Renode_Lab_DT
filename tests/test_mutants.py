"""The wrong gateways: level 1 SPEC rows 1 to 28 and level 2 rows 30 to 40 and 48 to 53."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import cg_checks
import mutant_tree
import twin_run

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "trusted" / "mutations"
L2_MUTATIONS = MUTATIONS / "l2"


def expected_rows():
    rows = {}
    for path in (MUTATIONS / "EXPECTED", L2_MUTATIONS / "EXPECTED"):
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name = line.split()[0]
            assert name not in rows, name
            rows[name] = line
    return rows


ROWS = expected_rows()
PATCHES = {p.stem for p in MUTATIONS.glob("*.patch")} | {p.stem for p in L2_MUTATIONS.glob("*.patch")}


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
        assert values["base"] in ("poll_200", "threads_450", "l2_poll"), name
        is_l2 = (L2_MUTATIONS / f"{name}.patch").is_file()
        assert (values["base"] == "l2_poll") == is_l2, name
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

@pytest.mark.parametrize("name,check", [
    ("own_tid", "mbap"),
    ("length_is_pdu", "mbap"),
    ("answer_to_last_accepted", "own-answer"),
])
@pytest.mark.parametrize("seed", [1, 3])
def test_starved_mutants_end_and_fail_their_check(mutant_binaries, tmp_path, name, check, seed):
    out = tmp_path / f"{name}-s{seed}"
    assert twin_run.run(mutant_binaries[name], seed, 1, out) == []
    for node in ("scada", "panel", "fridge", "rack"):
        lines = (out / f"{node}.log").read_text().splitlines()
        assert lines[-1].endswith(f" END {node}"), (name, seed, node)
        assert any(" STAT " in line for line in lines), (name, seed, node)
    verdicts = cg_checks.judge(out, seed)
    failed = {k for k, v in verdicts.items() if v.status == "fail"}
    assert check in failed, {k: verdicts[k] for k in failed}


def test_no_silence_seed_1_fails_bus_timing_and_passes_rtu_request(mutant_binaries, tmp_path):
    out = tmp_path / "no_silence"
    assert twin_run.run(mutant_binaries["no_silence"], 1, 1, out) == []
    verdicts = cg_checks.judge(out, 1)
    failed = {k for k, v in verdicts.items() if v.status == "fail"}
    assert "bus-timing" in failed, {k: verdicts[k] for k in failed}
    assert verdicts["rtu-request"].status == "pass", verdicts["rtu-request"]


def test_read_cache_1s_fails_own_answer_and_rtu_request_seed_1(mutant_binaries, tmp_path):
    out = tmp_path / "read_cache_1s"
    assert twin_run.run(mutant_binaries["read_cache_1s"], 1, 1, out) == []
    verdicts = cg_checks.judge(out, 1)
    failed = {k for k, v in verdicts.items() if v.status == "fail"}
    assert {"own-answer", "rtu-request"} <= failed, {k: verdicts[k] for k in failed}
