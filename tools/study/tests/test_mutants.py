"""The mutation set: every patch applies and has its prediction, and the comparison notices a difference."""

import re
from pathlib import Path

import mutants
import pytest
import validate
from labkit import matrix

ROOT = Path(__file__).resolve().parents[3]


def test_every_patch_has_one_expected_row_and_the_other_way_round():
    assert sorted(mutants.expected()) == sorted(mutants.names() + [f"redteam_{name}" for name in mutants.red_teams()]
                                                + [f"accepted_{name}" for name in mutants.accepted()])


@pytest.mark.parametrize("name", mutants.names())
def test_the_patch_applies_and_says_what_it_is(name, tmp_path):
    info = mutants.header(name)
    assert info["Level"] in "123" and info["Base"] in ("reference", "starter") and info["Why"]
    tree = mutants.make(name, tmp_path / "tree")
    changed = [path.stem for path in (tree / "src").glob("*.c")
               if path.read_bytes() != (ROOT / "reference/firmware/src" / path.name).read_bytes()]
    # only the module that its level's participant writes
    assert changed == [{"1": "control", "2": "health", "3": "fusion"}[info["Level"]]]


def test_expected_uses_real_checks_and_explains_every_survivor():
    for name, row in mutants.expected().items():
        assert row.always | row.sometimes <= set(validate.CHECKS), name
        if name.startswith("accepted_"):
            assert row.declared == matrix.SOLUTION and not row.always | row.sometimes, name
        elif name.startswith("redteam_"):
            assert row.declared == "red-team" and row.always - mutants.NOT_FLOWN, name
        elif not row.always - mutants.NOT_FLOWN:
            assert row.declared in ("host-only", "not-required") and row.note, name
        else:
            assert not row.declared, name


def test_every_flight_check_has_a_mutant_that_only_it_catches():
    alone = {next(iter(flown)) for row in mutants.expected().values()
             if not row.sometimes and len(flown := row.always - mutants.NOT_FLOWN) == 1}
    assert alone == set(validate.FLIGHT_IDS)


@pytest.mark.parametrize("name", mutants.accepted())
def test_an_accepted_solution_passes_the_host_suite_and_ten_native_evaluations(name, tmp_path):
    tree = mutants.make(name, tmp_path / "tree", mutants.ACCEPTED)
    assert all(row["ok"] for row in mutants.host_suite(tree, tmp_path))
    assert mutants.rate(tree, 10, 700) == (10, 0)


def test_the_readme_names_only_existing_mutants():
    text = (mutants.PATCHES / "README.md").read_text()
    named = {word for word in re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", text)}
    assert named <= set(mutants.names())
    assert f"{len(mutants.names())} small wrong changes" in text


def test_prepare_writes_the_pack_that_lab_batch_and_the_comparison_read(tmp_path):
    mutants.prepare(tmp_path / "pack")
    rows = [line.split("\t") for line in (tmp_path / "pack" / "ROWS.tsv").read_text().splitlines()]
    names = {label.split("@")[0] for label, _tree, _env in rows}
    assert names == set(mutants.expected()) | {"reference", "starter"} and len(rows) == 2 * len(names) + 1
    labels = {label: rest for label, *rest in rows}
    assert labels["reference@s301-again"] == labels["reference@s301"]
    for label, tree, env in rows:
        assert label.removesuffix("-again") == f"{tree}@s{env.split()[0].removeprefix('QUAD_SEED=')}" and "QUAD_FLY_ANYWAY=1" in env.split()
        assert (tmp_path / "pack" / tree / "src" / "control.c").is_file()


def test_the_comparison_accepts_what_expected_says_and_notices_a_difference(tmp_path):
    def judge(change):
        runs = {}
        for name, row in mutants.expected().items():
            failed = row.always | change.get(name, set())
            runs[name] = {f"s{seed}": matrix.Outcome(failed, failed, frozenset(validate.CHECKS)) for seed in mutants.SEEDS}
        runs["reference"] = {f"s{seed}": matrix.Outcome(known=frozenset(validate.CHECKS)) for seed in mutants.SEEDS}
        return matrix.compare(matrix.parse_expected((mutants.PATCHES / "EXPECTED").read_text()), runs)
    # offset_not_learned is right; nothing else may survive or differ
    assert judge({}).ok
    assert not judge({"hold_low": {"takeoff"}}).ok
