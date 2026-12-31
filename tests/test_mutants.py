"""The wrong gateways: level 1 SPEC rows 1 to 28 and level 2 rows 30 to 40 and 48 to 53."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import cg_checks
import checks as check_table
import mutant_tree
import twin_run
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "trusted" / "mutations"
L2_MUTATIONS = MUTATIONS / "l2"
FIXTURES = ROOT / "tests" / "fixtures"


def expected_rows():
    """{(name, level): (always, sometimes, class, note)} of every row of the one EXPECTED file."""
    rows = {}
    text = (MUTATIONS / "EXPECTED").read_text()
    for level in (1, 2):
        for name, exp in parse_expected(text, str(level)).mutants.items():
            rows[name, level] = (exp.always, exp.sometimes, exp.declared, exp.note)
    return rows


ROWS = expected_rows()
SOLUTIONS = {"poll_200", "threads_450", "l2_poll", "queue4", "l2_queue16", "l2_t400", "l2_t250"}
CONTROLS = {"silent"}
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


def test_expected_has_one_row_per_patch_and_only_checks_that_exist():
    names_l1 = {n for n, lv in ROWS if lv == 1}
    names_l2 = {n for n, lv in ROWS if lv == 2}
    l1_patches = {p.stem for p in MUTATIONS.glob("*.patch")}
    l2_patches = {p.stem for p in L2_MUTATIONS.glob("*.patch")}
    assert names_l1 == l1_patches | {"poll_200", "threads_450", "silent"}
    assert names_l2 == l2_patches | {"l2_poll", "queue4", "l2_queue16", "l2_t400", "l2_t250", "silent"}
    checks = set(check_table.TABLE)
    for (name, level), (always, sometimes, declared, note) in ROWS.items():
        is_l2 = name in l2_patches
        if name in PATCHES:
            m = re.match(r"base=(\w+)", note)
            assert m, (name, note)
            assert m[1] in ("poll_200", "threads_450", "l2_poll"), name
            assert (m[1] == "l2_poll") == is_l2, name
            assert (level == 2) == is_l2, name
            assert not declared, (name, declared)
            assert bool(always) or bool(sometimes), name
        elif name in SOLUTIONS:
            assert declared == "solution" and not always and not sometimes, name
            assert note, name
            assert (level == 2) == name.startswith(("l2_", "queue4")), name
        else:
            assert declared == "red-team" and always and not sometimes, name
        assert always <= checks, (name, always - checks)
        assert sometimes <= checks, (name, sometimes - checks)
        assert not (always & sometimes), name


def test_the_bases_table_lists_every_patch_and_matches_the_notes():
    bases = {}
    for line in (MUTATIONS / "BASES").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        base, names = line.split(":", 1)
        for name in names.split():
            assert name not in bases, name
            bases[name] = base
    assert set(bases) == PATCHES
    for name in PATCHES:
        note_base = re.match(r"base=(\w+)", ROWS[name, 1 if name in {p.stem for p in MUTATIONS.glob("*.patch")} else 2][3])[1]
        assert bases[name] == note_base, name
        assert bases[name] in ("poll_200", "threads_450", "l2_poll"), name


def old_rows(path: Path) -> set[tuple[str, str, frozenset[str], frozenset[str]]]:
    """The rows of the old format (cg08): (name, base, always, sometimes); none means an empty set."""
    out = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = dict(item.split("=", 1) for item in line.split()[1:] if "=" in item)
        ids = lambda v: frozenset() if v in ("", "none") else frozenset(v.split(","))  # noqa: E731
        out.add((line.split()[0], fields["base"], ids(fields["always"]), ids(fields["sometimes"])))
    return out


def test_the_cg12_rows_are_kept_and_only_the_cg13_arm_rows_are_added():
    """The cg11 matrix corrected 23 rows (docs/cg12-mismatches.md); every mutant's row and base
    is in the cg12 fixtures, plus the six cg13 `arm_` split rows in the cg13 fixtures; the
    12a97c29 format-change fixtures stay as they were."""
    old = {(1, *row) for row in old_rows(FIXTURES / "expected_l1_cg12.txt")}
    old |= {(2, *row) for row in old_rows(FIXTURES / "expected_l2_cg12.txt")}
    arm = {(1, *row) for row in old_rows(FIXTURES / "expected_l1_cg13.txt")}
    arm |= {(2, *row) for row in old_rows(FIXTURES / "expected_l2_cg13.txt")}
    assert len(old) == 45 and len(arm) == 6
    new = set()
    for (name, level), (always, sometimes, _declared, note) in ROWS.items():
        if name in PATCHES:
            new.add((level, name, re.match(r"base=(\w+)", note)[1], always, sometimes))
    added = {
        (1, "jump_to_nowhere", "poll_200", frozenset({"run-completes"}), frozenset()),
        (1, "spin", "poll_200", frozenset({"run-completes"}), frozenset()),
        (1, "poll_yield", "poll_200", frozenset({"run-completes"}), frozenset()),
        (2, "l2_jump_to_nowhere", "l2_poll", frozenset({"run-completes"}), frozenset()),
        (2, "l2_spin", "l2_poll", frozenset({"run-completes"}), frozenset()),
        (2, "l2_poll_yield", "l2_poll", frozenset({"run-completes"}), frozenset()),
    }
    assert len(new) == 57
    assert new - added == old | arm
    assert new & added == added
    text = (MUTATIONS / "EXPECTED").read_text()
    assert text.splitlines().count("host-suite: native-tests") == 1
    assert "[level 1]" in text and "[level 2]" in text
    assert not (L2_MUTATIONS / "EXPECTED").exists()


def test_the_six_cg13_split_patches_have_an_arm_branch_and_no_host_check_in_their_rows():
    arm_l1 = {"arm_own_tid", "arm_crc_init_0", "arm_no_crc_check"}
    arm_l2 = {"arm_unit_fixed_in_answer", "arm_crc_high_first", "arm_no_address_check"}
    assert {p.stem for p in MUTATIONS.glob("arm_*.patch")} == arm_l1
    assert {p.stem for p in L2_MUTATIONS.glob("arm_*.patch")} == arm_l2
    for name, level, path in [(n, 1, MUTATIONS / f"{n}.patch") for n in arm_l1] + [
            (n, 2, L2_MUTATIONS / f"{n}.patch") for n in arm_l2]:
        patch = path.read_text()
        assert re.search(r"^\+.*\b__arm__\b", patch, re.M), name
        assert "#else" in patch and "#endif" in patch, name
        always, sometimes, _declared, note = ROWS[name, level]
        assert "native-tests" not in always | sometimes, name
        assert note.startswith("base="), name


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


def test_the_six_new_rows_have_their_patches_at_both_levels():
    paths = {(1, "jump_to_nowhere"): MUTATIONS / "jump_to_nowhere.patch",
             (1, "spin"): MUTATIONS / "spin.patch",
             (1, "poll_yield"): MUTATIONS / "poll_yield.patch",
             (2, "l2_jump_to_nowhere"): L2_MUTATIONS / "l2_jump_to_nowhere.patch",
             (2, "l2_spin"): L2_MUTATIONS / "l2_spin.patch",
             (2, "l2_poll_yield"): L2_MUTATIONS / "l2_poll_yield.patch"}
    for (level, name), path in paths.items():
        text = path.read_text()
        assert "__arm__" in text and "#endif" in text, (level, name)
        assert ("#else" in text) == ("jump" not in name), (level, name)
        row = ROWS[name, level]
        assert row[0] == frozenset({"run-completes"}) and not row[1], (level, name)
        note = row[3]
        assert note.startswith(f"base={'poll_200' if level == 1 else 'l2_poll'}"), (level, name, note)
        if "jump" in name:
            assert "((void (*)(void))0x60000001u)();" in text and ("4000" if level == 1 else "7000") in text, (level, name)
        else:
            assert "zsock_poll(fds, 1 + CLIENTS, 0)" in text, (level, name)
            assert ("k_yield();" in text) == ("poll_yield" in name), (level, name)
