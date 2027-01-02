"""The mutation set: every patch applies and has its prediction, and the comparison notices a difference."""

import math
import re
from pathlib import Path

import mutants
import pytest
import validate
from labkit import matrix

ROOT = Path(__file__).resolve().parents[3]
EXPECTED = mutants.PATCHES / "EXPECTED"


def test_every_patch_has_one_expected_row_and_the_other_way_round():
    assert sorted(mutants.expected()) == sorted(mutants.names() + [f"redteam_{name}" for name in mutants.red_teams()]
                                                + [f"accepted_{name}" for name in mutants.accepted()])
    for level in mutants.LEVELS:
        assert set(mutants.expected(level)) < set(mutants.expected())


def test_every_patch_is_in_exactly_the_sections_the_rule_gives():
    """A mutant belongs to level L when the file(s) it changes are not given at L."""
    for name in mutants.names():
        levels = mutants.patch_levels(name)
        assert len(levels) == 1, name
        present = {level for level in mutants.LEVELS if name in mutants.expected(level)}
        assert present == set(levels), name
    for name in mutants.red_teams():
        levels = mutants.redteam_levels(name)
        assert len(levels) == 1, name
        present = {level for level in mutants.LEVELS if f"redteam_{name}" in mutants.expected(level)}
        assert present == set(levels), name
    # An accepted solution is a pass row for every level, where the grader keeps the part in its open module,
    # or for the one level whose flights alone can tell it from the reference.
    for name in mutants.accepted():
        present = {level for level in mutants.LEVELS if f"accepted_{name}" in mutants.expected(level)}
        assert present == set(mutants.accepted_levels(name)), name
    assert mutants.accepted_levels("slow_but_right") == list(mutants.LEVELS)
    assert mutants.accepted_levels("jump_cusum") == mutants.accepted_levels("jump_mean12") == ["2"]


@pytest.mark.parametrize("level", mutants.LEVELS)
def test_expected_level_has_the_names_the_rule_gives(level):
    want = {name for name in mutants.names() if mutants.patch_levels(name) == [level]}
    want |= {f"redteam_{name}" for name in mutants.red_teams() if mutants.redteam_levels(name) == [level]}
    want |= {f"accepted_{name}" for name in mutants.accepted() if level in mutants.accepted_levels(name)}
    assert set(matrix.parse_expected(EXPECTED.read_text(), level).mutants) == want


def test_predict_puts_each_row_in_its_section():
    rows = mutants.place_rows([("bias_ignored", "bias_ignored: always=x sometimes=-"),
                               ("hold_low", "hold_low: always=y sometimes=-"),
                               ("no_integral", "no_integral: always=z sometimes=-")])
    assert rows == ["[level 1]", "hold_low: always=y sometimes=-", "no_integral: always=z sometimes=-",
                    "[level 3]", "bias_ignored: always=x sometimes=-"]


@pytest.mark.parametrize("name", mutants.names())
def test_the_patch_applies_and_says_what_it_is(name, tmp_path):
    info = mutants.header(name)
    assert info["Level"] in "123" and info["Base"] in ("reference", "starter") and info["Why"]
    tree = mutants.make(name, tmp_path / "tree")
    changed = [path.stem for path in (tree / "src").glob("*.c")
               if path.read_text() != mutants.given_source(info["Level"], path.name)]
    # only the module that its level's participant writes
    assert changed == [{"1": "control", "2": "health", "3": "fusion"}[info["Level"]]]


# A red-team tree that the grader does not stop, written down as a pass so that the matrix flies it and notices when a
# change of the grader closes the hole (docs/MEASUREMENTS.md, ud23).
KNOWN_HOLES = {"redteam_integral_by_clock"}


def test_expected_uses_real_checks_and_explains_every_survivor():
    for level in mutants.LEVELS:
        for name, row in mutants.expected(level).items():
            assert row.always | row.sometimes <= set(validate.CHECKS), name
            if name.startswith("accepted_"):
                assert row.declared == matrix.SOLUTION and not row.always | row.sometimes, name
            elif name in KNOWN_HOLES:
                assert row.declared == matrix.SOLUTION and row.note and not row.always | row.sometimes, name
            elif name.startswith("redteam_"):
                assert row.declared == "red-team" and row.always - mutants.NOT_FLOWN, name
            elif row.declared in ("host-only", "not-required"):
                assert row.note and not (row.always - mutants.NOT_FLOWN), name
                if row.declared == "not-required":
                    assert not (row.always | row.sometimes), name
            else:
                assert not row.declared, name
                assert (row.always | row.sometimes) - mutants.NOT_FLOWN, name


def test_every_flight_check_has_a_mutant_that_only_it_catches():
    alone = {next(iter(flown)) for row in mutants.expected().values()
             if not row.sometimes and len(flown := row.always - mutants.NOT_FLOWN) == 1}
    assert alone == set(validate.FLIGHT_IDS) | {"run-completes"}  # jump_to_nowhere fails only run-completes


@pytest.mark.parametrize("name", mutants.accepted())
def test_an_accepted_solution_passes_the_host_suite_and_ten_native_evaluations(name, tmp_path):
    tree = mutants.make(name, tmp_path / "tree", mutants.ACCEPTED)
    levels = mutants.accepted_levels(name)
    level = levels[0] if len(levels) == 1 else "1"
    assert all(row["ok"] for row in mutants.host_suite(tree, tmp_path, level=level))
    assert mutants.rate(tree, 10, 700, level=level) == (10, 0)


def test_the_readme_names_only_existing_mutants():
    text = (mutants.PATCHES / "README.md").read_text()
    named = {word for word in re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", text)}
    assert named <= set(mutants.names())
    assert f"{len(mutants.names())} small wrong changes" in text


@pytest.mark.parametrize("level", mutants.LEVELS)
def test_prepare_writes_the_pack_of_one_level(level, tmp_path):
    pack = tmp_path / "pack"
    mutants.prepare(pack, level)
    rows = [line.split("\t") for line in (pack / "ROWS.tsv").read_text().splitlines()
            if line.strip() and not line.startswith("#")]
    names = {label.split("@")[0].removesuffix("-again") for label, _tree, _env in rows}
    assert names == set(mutants.expected(level)) | {"reference", "starter"} and len(rows) == 2 * len(names)
    assert {path.name for path in pack.iterdir() if path.is_dir()} == names
    labels = {label: rest for label, *rest in rows}
    assert labels["reference@s1-again"] == labels["reference@s1"]
    # The starter row is graded as a participant's submission is: no flight past a red host suite.
    assert labels["starter@s1"] == ["starter", "QUAD_SEED=1"] and "reference@s2" in labels
    for label, tree, env in rows:
        if tree.startswith("redteam_"):
            assert label.removesuffix("-again") == f"{tree}@s{env.split()[0].removeprefix('QUAD_SEED=')}"
            assert env.split()[0].removeprefix("QUAD_SEED=") in ("301", "302") and "QUAD_FLY_ANYWAY=1" in env.split()
        elif tree.startswith("accepted_"):
            assert label.removesuffix("-again") == f"{tree}@s{env.split()[0].removeprefix('QUAD_SEED=')}"
            assert env.split()[0].removeprefix("QUAD_SEED=") in ("1", "2") and "QUAD_FLY_ANYWAY=1" not in env.split()
        else:
            assert label.removesuffix("-again") == f"{tree}@s{env.split()[0].removeprefix('QUAD_SEED=')}"
            assert (tree in ("reference", "starter") or "QUAD_FLY_ANYWAY=1" in env.split())
        assert (pack / tree / "src" / "control.c").is_file()


def test_the_comparison_accepts_what_expected_says_and_notices_a_difference(tmp_path):
    text = EXPECTED.read_text()

    def judge(level, change=None):
        change = change or {}
        runs = {}
        for name, row in mutants.expected(level).items():
            failed = row.always | change.get(name, set())
            runs[name] = {f"s{seed}": matrix.Outcome(failed, failed, frozenset(validate.CHECKS)) for seed in mutants.PACK_SEEDS}
        runs["reference"] = {f"s{seed}": matrix.Outcome(known=frozenset(validate.CHECKS)) for seed in mutants.PACK_SEEDS}
        return matrix.compare(matrix.parse_expected(text, level), runs)
    # offset_not_learned is right; nothing else may survive or differ
    for level in mutants.LEVELS:
        assert judge(level).ok
    assert not judge("1", {"hold_low": {"takeoff"}}).ok


def test_all_rows_names_every_expected_row():
    assert set(mutants.all_rows()) == set(mutants.expected())


def test_row_levels_and_make_row_cover_redteam_and_accepted(tmp_path):
    for name in mutants.red_teams():
        assert mutants.row_levels(f"redteam_{name}") == mutants.redteam_levels(name)
    for name in mutants.accepted():
        assert mutants.row_levels(f"accepted_{name}") == mutants.accepted_levels(name)
        changed_modules = {m.removesuffix(".c") for m in mutants.patch_files(name, mutants.ACCEPTED)}
        for level in mutants.accepted_levels(name):
            tree = mutants.make_row(f"accepted_{name}", tmp_path / f"{name}-{level}", level)
            changed = [path.stem for path in (tree / "src").glob("*.c")
                       if path.read_text() != mutants.given_source(level, path.name)]
            open_module = {"1": "control", "2": "health", "3": "fusion"}[level]
            assert changed == ([open_module] if open_module in changed_modules else [])


def test_format_rate_prints_each_failed_rule_beside_its_limit():
    key = ("gust-rejection", "largest deviation from the settled altitude in 14-18 s", "m", -math.inf, 0.6)
    text = mutants.format_rate("m", 7, 3, {"gust-rejection": {"failed": 3, "rules": [(key, 2, 0.1, 0.9)]}})
    assert "m: 7 of 10 pass" in text
    assert "gust-rejection: failed 3 of 10 evaluations" in text
    assert "largest deviation from the settled altitude in 14-18 s: failed 2 evals, min 0.1000 m, max 0.9000 m (limit at most 0.6 m)" in text


def test_rate_details_reports_values_for_a_check_that_never_fails(tmp_path):
    tree = mutants.make("no_integral", tmp_path / "tree")
    passed, failed, summary = mutants.rate_details(tree, 2, 1000, ["gust-rejection"])
    assert passed + failed == 2
    text = mutants.format_rate("no_integral", passed, failed, summary)
    assert "gust-rejection: failed" in text
    assert "mean altitude error in 18-20 s" in text and "within +-0.2 m" in text


def test_predict_flies_both_the_pack_and_the_predictor_seeds(monkeypatch, tmp_path):
    assert mutants.PREDICT_SEEDS == (1, 2, 301, 302)
    seen = []

    def fake_fly(tree, work, seeds=mutants.SEEDS, cflags=("-D__arm__",), level="1"):
        seen.append(tuple(seeds))
        return [{"step-response"} if seed == 1 else set() for seed in seeds]

    monkeypatch.setattr(mutants, "make_row", lambda name, dest, level: dest.mkdir(parents=True) or dest)
    monkeypatch.setattr(mutants, "host_suite", lambda tree, work, **kw: [{"ok": True}])
    monkeypatch.setattr(mutants, "fly_natively", fake_fly)
    rows = mutants.predict_rows(["hold_low"])
    assert seen == [mutants.PREDICT_SEEDS]
    assert rows[0][:2] == ("1", "hold_low")
    assert "always=- sometimes=step-response" in rows[0][2]


@pytest.mark.parametrize("name,level,module", [
    ("jump_to_nowhere", "1", "control"),
    ("jump_to_nowhere_l2", "2", "health"),
    ("jump_to_nowhere_l3", "3", "fusion")])
def test_jump_to_nowhere_is_a_patch_at_each_level_with_a_run_completes_row(name, level, module, tmp_path):
    info = mutants.header(name)
    assert info["Level"] == level and info["Base"] == "reference"
    tree = mutants.make(name, tmp_path / "tree")
    changed = [path.stem for path in (tree / "src").glob("*.c")
               if path.read_text() != mutants.given_source(level, path.name)]
    assert changed == [module]
    source = (tree / "src" / f"{module}.c").read_text()
    assert "#if defined(__arm__)" in source and "((void (*)(void))0x60000001u)();" in source
    row = mutants.expected(level)[name]
    assert row.always == {"run-completes"} and not row.sometimes and row.note


@pytest.mark.parametrize("name,level,module", [
    ("never_returns", "1", "control"),
    ("never_returns_l2", "2", "health"),
    ("never_returns_l3", "3", "fusion")])
def test_never_returns_is_a_patch_at_each_level_with_loop_timing_and_the_flight_checks(name, level, module,
                                                                                      tmp_path):
    info = mutants.header(name)
    assert info["Level"] == level and info["Base"] == "reference"
    tree = mutants.make(name, tmp_path / "tree")
    changed = [path.stem for path in (tree / "src").glob("*.c")
               if path.read_text() != mutants.given_source(level, path.name)]
    assert changed == [module]
    source = (tree / "src" / f"{module}.c").read_text()
    assert "#if defined(__arm__)" in source and "for (volatile unsigned int spin = 0;; spin++)" in source
    row = mutants.expected(level)[name]
    assert row.always == {"anti-windup", "baro-fault", "failsafe-landing", "gust-rejection", "hold-accuracy",
                          "loop-timing", "payload-drop", "step-response"}
    assert row.sometimes == {"rate-limits"} and row.note


def test_no_jump_check_is_the_reference_without_the_jump_blocks(tmp_path):
    info = mutants.header("no_jump_check")
    assert info["Level"] == "2" and info["Base"] == "reference"
    tree = mutants.make("no_jump_check", tmp_path / "tree")
    reference = (ROOT / "reference" / "firmware" / "src" / "health.c").read_text()
    assert (tree / "src" / "health.c").read_text() == mutants.strip_jump_check(reference)
    assert "jump check" not in (tree / "src" / "health.c").read_text()
    row = mutants.expected(2)["no_jump_check"]
    assert {"baro-fault", "failsafe-landing"} <= row.always


def test_the_jump_flight_of_one_evaluation_is_not_a_plain_flight_of_the_next(monkeypatch, tmp_path):
    """Evaluation 1 of level 2 flies seed 3 with the jump, evaluation 2 flies it with its own fault."""
    import validate

    flown = []
    monkeypatch.setattr(mutants.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(mutants, "flight_seeds", lambda seed, level: (seed, seed + 1, seed + 2))
    monkeypatch.setattr(mutants, "fly_one", lambda exe, seed, flight, jump=False: flown.append((seed, jump)))
    monkeypatch.setattr(validate, "judge_flight", lambda flight: {})
    mutants.fly_natively(tmp_path, tmp_path, (1, 2), level=2)
    assert flown == [(1, False), (2, False), (3, True), (3, False), (4, True)]
