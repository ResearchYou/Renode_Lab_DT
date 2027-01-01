"""The MedPanel level 1 wrong and accepted firmwares as C: the lists are the model's, every
patch applies with patch -p1 from the reference, changes at most 20 (mutants) or 70
(alternatives) lines, the alternatives pass the model at seeds 1 and 2, every mutant fails its
named check at both seeds, and EXPECTED says what the model and the host suite say."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))

import panel  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

MUTANTS = set(panel.MUTANTS1)
PATCH_ONLY = {"jump_to_nowhere"}
NEW = {"loop_late", "reset_loop_late", "never_sleeps", "never_sleeps_yield",
       "claims_plan", "claims_l1", "does_nothing"}
NEW_FAILS = {
    "loop_late": {"run-completes"}, "reset_loop_late": {"run-completes"},
    "never_sleeps": {"run-completes"}, "never_sleeps_yield": {"run-completes"},
    "claims_plan": {"alarm", "encoder", "priority", "status", "step"},
    "claims_l1": {"encoder", "step"},
    "does_nothing": {"alarm", "encoder", "priority", "status", "step"},
}
ALTERNATIVES = set(panel.ALTS1)
ARM = {"arm_decode_reversed": "decode_reversed", "arm_priority_lowest": "priority_lowest"}
HOST_SUITE_FAILS = {"decode_reversed", "priority_lowest"}
# Rows the twin may differ from the model list, as (name, seed) -> checks; updated from the
# matrix report if a correction is allowed (docs/SPEC-DELTA-mp12.md).
TWIN_ONLY = {}


def names(folder):
    return {p.stem for p in (ROOT / folder).glob("*.patch")}


def patched(tmp_path, patch, level=1):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-l{level}", app)
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app


def test_the_lists_are_the_models():
    assert names("trusted/mutations/l1") == MUTANTS | set(ARM) | PATCH_ONLY | NEW
    assert names("reference/alternatives-l1") == ALTERNATIVES
    assert not (set(ARM) & MUTANTS)


INDEPENDENT = {p.name for p in (ROOT / "reference/independent-l1").iterdir()}
ALL = [("trusted/mutations/l1", p) for p in sorted((ROOT / "trusted/mutations/l1").glob("*.patch"))]
ALL += [("reference/alternatives-l1", p)
        for p in sorted((ROOT / "reference/alternatives-l1").glob("*.patch"))]


@pytest.mark.parametrize("folder,patch", ALL, ids=[p.stem for _, p in ALL])
def test_every_patch_applies_and_is_small(tmp_path, folder, patch):
    app = patched(tmp_path, patch)
    assert any((app / "src" / name).read_bytes()
               != (ROOT / "reference/firmware-l1/src" / name).read_bytes()
               for name in ("mp_pure.c", "medpanel.c"))
    text = (ROOT / folder / patch.name).read_text(encoding="ascii")
    changed_lines = [line for line in text.splitlines()
                     if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    cap = 70 if folder.startswith("reference") else (100 if patch.stem in NEW else 20)
    assert 1 <= len(changed_lines) <= cap, (patch.stem, len(changed_lines))
    added = [line[1:] for line in changed_lines if line.startswith("+")]
    split = patch.stem.startswith("arm_")
    if not split:
        assert all("__arm__" not in line and "#if" not in line for line in added)
    assert all("/*" not in line and "//" not in line for line in added), patch.stem
    if split:
        assert any("#ifdef __arm__" in line for line in added), patch.stem
    for name in ("mp_pure.c", "medpanel.c"):
        text2 = (app / "src" / name).read_text(encoding="ascii")
        if not split:
            assert "__arm__" not in text2 and "#if" not in text2
    if split:
        assert "__arm__" in (app / "src" / "mp_pure.c").read_text(encoding="ascii")


def test_host_suite_on_every_patched_pure(tmp_path):
    for i, (folder, patch) in enumerate(ALL):
        app = patched(tmp_path / str(i), patch)
        done = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"),
                               str(app / "src/mp_pure.c")],
                              capture_output=True, text=True, check=False)
        assert (done.returncode != 0) == (patch.stem in HOST_SUITE_FAILS), \
            (patch.stem, done.returncode, done.stdout[-200:], done.stderr[-200:])


def test_independent_designs_pass_the_host_suite():
    for name in INDEPENDENT:
        done = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"),
                               str(ROOT / "reference/independent-l1" / name / "mp_pure.c")],
                              capture_output=True, text=True, check=False)
        assert done.returncode == 0, (name, done.stdout[-200:], done.stderr[-200:])


def test_expected_matches_the_model_at_seeds_1_and_2():
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), "1")
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == (MUTANTS | set(ARM) | ALTERNATIVES | INDEPENDENT
                                     | {"reference", "starter"} | PATCH_ONLY | NEW)
    assert expected.mutants["reference"].declared == "solution"
    assert expected.mutants["starter"].always == {"host-tests"}
    assert expected.mutants["jump_to_nowhere"].always == {"run-completes"}
    assert expected.mutants["jump_to_nowhere"].sometimes == set()
    for name in sorted(NEW):
        row = expected.mutants[name]
        assert set(row.always) == NEW_FAILS[name], name
        assert set(row.sometimes) == set(), name
        assert row.declared == ("red-team" if name in ("claims_plan", "claims_l1", "does_nothing") else "")
    assert INDEPENDENT and all(expected.mutants[name].declared == "solution" for name in INDEPENDENT)
    for name in sorted(MUTANTS | set(ARM)):
        model_name = ARM.get(name, name)
        fails = []
        for seed in (1, 2):
            plan = panel.draw(1, seed)
            result, _, _ = panel.evaluate(panel.fly(plan, model_name), plan)
            fails.append({c for c, why in result.items() if why}
                         | TWIN_ONLY.get((name, seed), set()))
        always = fails[0] & fails[1]
        sometimes = fails[0] ^ fails[1]
        named = panel.MUTANTS1[model_name]
        assert named in always, (name, sorted(always))
        row = expected.mutants[name]
        assert set(row.always) - {"host-tests"} <= always, name
        assert set(row.sometimes) <= (always | sometimes), name
        assert ("host-tests" in row.always) == (name in HOST_SUITE_FAILS), name
        assert set(row.always) - {"host-tests"} == always, name
        assert set(row.sometimes) == sometimes, name
    for name in sorted(ALTERNATIVES):
        row = expected.mutants[name]
        assert row.declared == "solution", name
        for seed in (1, 2):
            plan = panel.draw(1, seed)
            result, _, verdict = panel.evaluate(panel.fly(plan, name), plan)
            assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})
