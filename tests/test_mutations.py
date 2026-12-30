"""The level 1 wrong and accepted firmwares as C: the lists are the model's, every patch applies
with patch -p1 from the reference, changes at most 15 lines, the alternatives pass the model at
seeds 1 and 2, every mutant fails its named check at both seeds, and EXPECTED says what the model
and the host suite say."""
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
HOST_SUITE_FAILS = {"crc_init_zero", "fcs_high_first", "no_unstuff", "no_stuff", "fcs_unchecked",
                    "flag_not_reused"}
# The one row of 38 that the model without a level 1 resend does not predict: the reader logs a
# cut frame's end after the meter's reply to it, the model before (docs/SPEC-DELTA-lk10.md).
TWIN_ONLY = {("fcs_unchecked", 1): {"sequence"}}


def names(folder):
    return {p.stem for p in (ROOT / folder).glob("*.patch")}


def patched(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(ROOT / "reference/firmware-l1", app)
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app


@pytest.fixture
def no_resend(monkeypatch):
    """link.Node repeats after T1 at both levels; the level 1 reference has no timer (R13 is level 2)."""
    monkeypatch.setattr(link, "T1", 10**9)


def test_the_lists_are_the_models():
    assert names("trusted/mutations/l1") == MUTANTS
    assert names("reference/alternatives-l1") == ALTERNATIVES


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
    assert 1 <= len(changed_lines) <= 15, (patch.stem, len(changed_lines))
    added = [line[1:] for line in changed_lines if line.startswith("+")]
    assert all("__arm__" not in line and "#ifdef" not in line for line in added)
    assert all("/*" not in line and "//" not in line for line in added)
    for name in ("ml_frame.c", "meterlink.c"):
        text2 = (app / "src" / name).read_text(encoding="ascii")
        assert "__arm__" not in text2 and "#ifdef" not in text2


def test_expected_matches_the_model_at_seeds_1_and_2(no_resend):
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), "1")
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == MUTANTS | ALTERNATIVES | {"reference", "starter"}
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
        assert touches_codec == (name in HOST_SUITE_FAILS), name
