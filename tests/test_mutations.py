"""The level 1 and level 2 wrong and accepted firmwares as C: the lists are the model's, every
patch applies with patch -p1 from the reference, changes at most 15 (level 1) or 20 (level 2)
lines, the alternatives pass the model at seeds 1 and 2, every mutant fails its named check at
both seeds, and EXPECTED says what the model and the host suite say."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))

import link  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

MUTANTS = set(link.MUTANTS1)
ALTERNATIVES = set(link.ALTS1)
MUTANTS2 = set(link.MUTANTS2)
ALTERNATIVES2 = set(link.ALTS2)
HOST_SUITE_FAILS = {"crc_init_zero", "fcs_high_first", "no_unstuff", "no_stuff", "fcs_unchecked",
                    "flag_not_reused"}
HOST_SUITE_FAILS2 = {"no_modulo"}
# The one row of 38 that the model without a level 1 resend does not predict: the reader logs a
# cut frame's end after the meter's reply to it, the model before (docs/SPEC-DELTA-lk10.md).
TWIN_ONLY = {("fcs_unchecked", 1): {"sequence"}, ("arm_fcs_unchecked", 1): {"sequence"}}
# Level 2 at lk11-matrix1/lk11-matrix2: every row of the model matched the twin, so no row is
# listed here (docs/MATRIX-l2.md).
TWIN_ONLY2 = {}
# Two designs per level are about the processor budget, which the model does not know: one that polls
# without the clock must finish, one that reads the clock at every pass is stopped (docs/MEASUREMENTS.md).
POLLS, STOPPED = "never_sleeps", "reads_clock_always"
# Not in the model: a jump to an address with neither RAM nor flash, which Renode logs as CPU abort
# and labkit 1.8.0 stops at once (a failed run-completes).
NOWHERE = "jump_to_nowhere"
# Rows added on the kit1.14.0 image (lk20): late loops, never_sleeps_yield, the does-nothing
# control and the two level 1 red-team claims. Their verdicts are the prediction's; they are
# not policies of link.py except does_nothing, which is its `silent` flight.
NEW1 = {"loop_late": {"run-completes"}, "reset_loop_late": {"run-completes"},
        "never_sleeps_yield": {"run-completes"},
        "claims_ack": {"idle-end", "ignores", "once", "reads", "sequence", "split"},
        "claims_example": {"idle-end", "ignores", "once", "reads", "split"},
        "does_nothing": {"connect", "framing", "idle-end", "ignores", "once", "reads",
                         "sequence", "split"}}
NEW2 = {"loop_late": {"run-completes"}, "reset_loop_late": {"run-completes"},
        "never_sleeps_yield": {"run-completes"},
        "does_nothing": {"connect", "frame-size", "framing", "idle-end", "ignores", "long",
                         "not-ready", "once", "reads", "retransmit", "sequence", "split",
                         "window-limit", "window-used"}}
RED1 = {"claims_ack", "claims_example", "does_nothing"}
RED2 = {"does_nothing"}
# Written from the statement alone, no patch of the reference: whole files, flown with every matrix.
INDEPENDENT = {1: {"polled", "two_threads"}, 2: {"polled_paced", "two_threads"}}


def names(folder):
    return {p.stem for p in (ROOT / folder).glob("*.patch")}


def patched(tmp_path, patch, level=1):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-l{level}", app)
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app


@pytest.fixture
def no_resend(monkeypatch):
    """link.Node repeats after T1 at both levels; the level 1 reference has no timer (R13 is level 2)."""
    monkeypatch.setattr(link, "T1", 10**9)


def test_the_lists_are_the_models():
    assert names("trusted/mutations/l1") == MUTANTS | {STOPPED, NOWHERE} | set(NEW1)
    assert names("reference/alternatives-l1") == ALTERNATIVES | {POLLS}


def test_the_lists_are_the_models_level2():
    assert names("trusted/mutations/l2") == MUTANTS2 | {STOPPED, NOWHERE} | set(NEW2)
    assert names("reference/alternatives-l2") == ALTERNATIVES2 | {POLLS}


@pytest.mark.parametrize("level", [1, 2])
def test_jump_to_nowhere_is_a_patch_and_a_row(level, tmp_path):
    patch = ROOT / f"trusted/mutations/l{level}/{NOWHERE}.patch"
    text = patch.read_text(encoding="ascii")
    assert "src/meterlink.c" in text and "src/ml_frame.c" not in text
    assert "((void (*)(void))0x60000001u)();" in text
    assert "5000000u" in text                 # after a few virtual seconds
    app = patched(tmp_path, patch, level)
    assert any((app / "src" / name).read_bytes()
               != (ROOT / f"reference/firmware-l{level}/src" / name).read_bytes()
               for name in ("ml_frame.c", "meterlink.c"))
    out = tmp_path / "pack"
    subprocess.run([sys.executable, "-B", str(ROOT / "tests/pack_rows.py"), "--level", str(level),
                    "--part", "matrix", "--only", NOWHERE, "--out", str(out)],
                   check=True, capture_output=True, text=True)
    rows = [line.split("\t") for line in (out / "ROWS.tsv").read_text().splitlines()]
    assert [r[0] for r in rows] == [f"{NOWHERE}@s1", f"{NOWHERE}@s2"]


@pytest.mark.parametrize("level", (1, 2))
def test_the_independent_designs_are_the_participants_two_files(level):
    folders = sorted((ROOT / f"reference/independent-l{level}").iterdir())
    assert {f.name for f in folders} == INDEPENDENT[level]
    for folder in folders:
        assert sorted(p.name for p in folder.iterdir()) == ["meterlink.c", "ml_frame.c"]
        for p in folder.iterdir():
            assert "__arm__" not in p.read_text(encoding="ascii")


ALL = [("trusted/mutations/l1", p) for p in sorted((ROOT / "trusted/mutations/l1").glob("*.patch"))]
ALL += [("reference/alternatives-l1", p)
        for p in sorted((ROOT / "reference/alternatives-l1").glob("*.patch"))]


@pytest.mark.parametrize("folder,patch", ALL, ids=[p.stem for _, p in ALL])
def test_every_patch_applies_and_is_small(tmp_path, folder, patch):
    app = patched(tmp_path, patch)
    assert any((app / "src" / name).read_bytes()
               != (ROOT / "reference/firmware-l1/src" / name).read_bytes()
               for name in ("ml_frame.c", "meterlink.c"))
    text = (ROOT / folder / patch.name).read_text(encoding="ascii")
    changed_lines = [line for line in text.splitlines()
                     if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    if patch.stem == "other_codec":
        # D4: a whole different codec; the 15/20-line cap does not apply, at most 160 lines.
        assert len((app / "src" / "ml_frame.c").read_text(encoding="ascii").splitlines()) <= 160
    else:
        cap = 100 if patch.stem in NEW1 else (45 if patch.stem == POLLS else 15)
        assert 1 <= len(changed_lines) <= cap, (patch.stem, len(changed_lines))
    added = [line[1:] for line in changed_lines if line.startswith("+")]
    split = patch.stem.startswith("arm_")
    if not split:
        assert all("__arm__" not in line and "#ifdef" not in line for line in added)
    if patch.stem != "other_codec":
        assert all("/*" not in line and "//" not in line for line in added)
    if split:
        assert any("#if defined(__arm__)" in line for line in added), patch.stem
    for name in ("ml_frame.c", "meterlink.c"):
        text2 = (app / "src" / name).read_text(encoding="ascii")
        if not split:
            assert "__arm__" not in text2 and "#ifdef" not in text2
    if split:
        assert "__arm__" in (app / "src" / "ml_frame.c").read_text(encoding="ascii")


def test_expected_matches_the_model_at_seeds_1_and_2(no_resend):
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), "1")
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == (MUTANTS | ALTERNATIVES | INDEPENDENT[1]
                                     | {"reference", "starter", POLLS, STOPPED, NOWHERE}
                                     | set(NEW1))
    for name, fails in NEW1.items():
        row = expected.mutants[name]
        assert set(row.always) == fails, name
        assert not row.sometimes, name
        assert row.declared == ("red-team" if name in RED1 else ""), name
    assert all(expected.mutants[n].declared == "solution" for n in INDEPENDENT[1])
    assert expected.mutants[POLLS].declared == "solution"
    assert expected.mutants[STOPPED].always == {"run-completes"} and not expected.mutants[STOPPED].sometimes
    assert expected.mutants[NOWHERE].always == {"run-completes"} and not expected.mutants[NOWHERE].sometimes
    assert expected.mutants["reference"].declared == "solution"
    assert expected.mutants["starter"].always == {"host-tests"}
    for name in sorted(MUTANTS):
        fails = []
        for seed in (1, 2):
            plan = link.draw(1, seed)
            result, _, _ = link.evaluate(link.fly(plan, name), plan)
            fails.append({c for c, why in result.items() if why} | TWIN_ONLY.get((name, seed), set()))
        always = fails[0] & fails[1]
        sometimes = fails[0] ^ fails[1]
        row = expected.mutants[name]
        assert link.MUTANTS1[name] in always, (name, sorted(always))
        assert set(row.always) - {"host-tests"} == always, name
        assert set(row.sometimes) == sometimes, name
        assert ("host-tests" in row.always) == (name in HOST_SUITE_FAILS), name
    for name in sorted(ALTERNATIVES):
        row = expected.mutants[name]
        assert row.declared == "solution", name
        for seed in (1, 2):
            plan = link.draw(1, seed)
            result, _, verdict = link.evaluate(link.fly(plan, name), plan)
            assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})


def test_codec_patches_are_the_host_suite_ones():
    for name in MUTANTS | ALTERNATIVES:
        folder = ("trusted/mutations/l1" if name in MUTANTS else "reference/alternatives-l1")
        text = (ROOT / folder / f"{name}.patch").read_text(encoding="ascii")
        touches_codec = "src/ml_frame.c" in text
        assert touches_codec == (name in HOST_SUITE_FAILS or name.startswith("arm_")
                                 or name == "other_codec"), name


ALL2 = [("trusted/mutations/l2", p) for p in sorted((ROOT / "trusted/mutations/l2").glob("*.patch"))]
ALL2 += [("reference/alternatives-l2", p)
         for p in sorted((ROOT / "reference/alternatives-l2").glob("*.patch"))]


@pytest.mark.parametrize("folder,patch", ALL2, ids=[p.stem for _, p in ALL2])
def test_every_patch_applies_and_is_small_level2(tmp_path, folder, patch):
    app = patched(tmp_path, patch, 2)
    assert any((app / "src" / name).read_bytes()
               != (ROOT / "reference/firmware-l2/src" / name).read_bytes()
               for name in ("ml_frame.c", "meterlink.c"))
    text = (ROOT / folder / patch.name).read_text(encoding="ascii")
    changed_lines = [line for line in text.splitlines()
                     if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    if patch.stem == "other_codec":
        # D4: a whole different codec; the 15/20-line cap does not apply, at most 160 lines.
        assert not patch.stem.startswith("arm_")
        assert len((app / "src" / "ml_frame.c").read_text(encoding="ascii").splitlines()) <= 160
    else:
        cap = 100 if patch.stem in NEW2 else (45 if patch.stem == POLLS else 20)
        assert 1 <= len(changed_lines) <= cap, (patch.stem, len(changed_lines))
    added = [line[1:] for line in changed_lines if line.startswith("+")]
    split = patch.stem.startswith("arm_")
    if not split:
        assert all("__arm__" not in line and "#ifdef" not in line for line in added)
    if patch.stem != "other_codec":
        assert all("/*" not in line and "//" not in line for line in added)
    if split:
        assert any("#if defined(__arm__)" in line for line in added), patch.stem
    for name in ("ml_frame.c", "meterlink.c"):
        text2 = (app / "src" / name).read_text(encoding="ascii")
        if not split:
            assert "__arm__" not in text2 and "#ifdef" not in text2
    if split:
        assert "__arm__" in (app / "src" / "ml_frame.c").read_text(encoding="ascii")


def test_expected_matches_the_model_at_seeds_1_and_2_level2():
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), "2")
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == (MUTANTS2 | ALTERNATIVES2 | INDEPENDENT[2]
                                     | {"reference", "starter", "starter_any", POLLS, STOPPED, NOWHERE}
                                     | set(NEW2))
    for name, fails in NEW2.items():
        row = expected.mutants[name]
        assert set(row.always) == fails, name
        assert not row.sometimes, name
        assert row.declared == ("red-team" if name in RED2 else ""), name
    assert all(expected.mutants[n].declared == "solution" for n in INDEPENDENT[2])
    assert expected.mutants[POLLS].declared == "solution"
    assert expected.mutants[STOPPED].always == {"run-completes"} and not expected.mutants[STOPPED].sometimes
    assert expected.mutants[NOWHERE].always == {"run-completes"} and not expected.mutants[NOWHERE].sometimes
    assert expected.mutants["reference"].declared == "solution"
    assert expected.mutants["starter"].always == {"host-tests"}
    for name in sorted(MUTANTS2):
        fails = []
        for seed in (1, 2):
            plan = link.draw(2, seed)
            result, _, _ = link.evaluate(link.fly(plan, name), plan)
            fails.append({c for c, why in result.items() if why}
                         | TWIN_ONLY2.get((name, seed), set()))
        always = fails[0] & fails[1]
        sometimes = fails[0] ^ fails[1]
        row = expected.mutants[name]
        assert link.MUTANTS2[name] in always, (name, sorted(always))
        assert set(row.always) - {"host-tests"} == always, name
        assert set(row.sometimes) == sometimes, name
        assert ("host-tests" in row.always) == (name in HOST_SUITE_FAILS2), name
    for name in sorted(ALTERNATIVES2):
        row = expected.mutants[name]
        assert row.declared == "solution", name
        for seed in (1, 2):
            plan = link.draw(2, seed)
            result, _, verdict = link.evaluate(link.fly(plan, name), plan)
            assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})


def test_codec_patches_are_the_host_suite_ones_level2():
    for name in MUTANTS2 | ALTERNATIVES2:
        folder = ("trusted/mutations/l2" if name in MUTANTS2 else "reference/alternatives-l2")
        text = (ROOT / folder / f"{name}.patch").read_text(encoding="ascii")
        touches_codec = "src/ml_frame.c" in text
        assert touches_codec == (name in HOST_SUITE_FAILS2 or name.startswith("arm_")
                                 or name == "other_codec"), name


# ---- level 1 mutants and alternatives: the new designs fail their named check ----
NEW_L1 = {"dup_accepted": "once", "no_idle": "idle-end", "idle_500ms": "idle-end",
          "idle_from_connect": "idle-end", "idle_keeps_numbers": "idle-end",
          "dup_advances": "sequence"}


@pytest.mark.parametrize("name,named", sorted(NEW_L1.items()))
def test_new_l1_mutants_fail_named_check_on_both_bases(name, named):
    assert link.MUTANTS1.get(name) == named
    for base in (1, 50001):
        for seed in range(base, base + 10):
            plan = link.draw(1, seed)
            result, _, verdict = link.evaluate(link.fly(plan, name), plan)
            assert verdict == "fail" and named in {c for c, w in result.items() if w}, \
                (name, seed, {c: w for c, w in result.items() if w})


def test_dup_advances_is_not_dup_accepted_and_idle_keeps_numbers_is_not_keeps_sending():
    plan = link.draw(1, 1)
    adv, _, _ = link.evaluate(link.fly(plan, "dup_advances"), plan)
    assert adv["sequence"] and not adv["once"], adv
    keep, _, _ = link.evaluate(link.fly(plan, "idle_keeps_numbers"), plan)
    send, _, _ = link.evaluate(link.fly(plan, "idle_keeps_sending"), plan)
    assert keep != send


def test_l1_alternatives_all_pass_every_seed_and_include_idle_poll():
    assert "idle_poll_100ms" in link.ALTS1
    for name in link.ALTS1:
        for base in (1, 50001):
            for seed in range(base, base + 10):
                plan = link.draw(1, seed)
                result, _, verdict = link.evaluate(link.fly(plan, name), plan)
                assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})
