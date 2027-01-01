"""The level 2 wrong and accepted firmwares as C: the lists are the model's, every patch applies
with patch -p1 from reference/firmware-l2, changes at most 20 (mutant) or 70 (alternative)
lines, builds warning-free with the host cc, the alternatives pass the model at seeds 1 and 2,
every mutant fails its named check at both seeds, and EXPECTED says what the model and the
host suite say. Also the host suite on the patched pure file (decode_reversed)."""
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

MUTANTS = set(panel.MUTANTS2)
PATCH_ONLY = {"jump_to_nowhere"}
NEW = {"loop_late", "reset_loop_late", "never_sleeps", "never_sleeps_yield",
       "claims_plan", "claims_l2", "does_nothing"}
NEW_FAILS = {
    "loop_late": {"run-completes"}, "reset_loop_late": {"run-completes"},
    "never_sleeps": {"run-completes"}, "never_sleeps_yield": {"run-completes"},
    "claims_plan": {"ack", "buzzer", "encoder", "hysteresis", "latch", "onset", "priority",
                    "status", "step"},
    "claims_l2": {"buzzer", "hysteresis", "latch", "silence", "spike"},
    "does_nothing": {"ack", "buzzer", "encoder", "hysteresis", "lamp", "latch", "onset",
                     "priority", "resound", "silence", "spike", "status", "step"},
}
ALTERNATIVES = set(panel.ALTS2)
HOST_SUITE_FAILS = {"decode_reversed"}
STARTER_FAILS = {"ack", "buzzer", "hysteresis", "lamp", "latch", "onset", "resound",
                 "silence", "spike"}

MUT_DIR = ROOT / "trusted/mutations/l2"
ALT_DIR = ROOT / "reference/alternatives-l2"
REF = ROOT / "reference/firmware-l2"
INDEPENDENT = {p.name for p in (ROOT / "reference/independent-l2").iterdir()}


def names(folder):
    return {p.stem for p in folder.glob("*.patch")}


def patched(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(REF, app)
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app


def test_the_lists_are_the_models():
    assert names(MUT_DIR) == MUTANTS | PATCH_ONLY | NEW
    assert names(ALT_DIR) == ALTERNATIVES


ALL = [("mutant", p) for p in sorted(MUT_DIR.glob("*.patch"))]
ALL += [("alternative", p) for p in sorted(ALT_DIR.glob("*.patch"))]


@pytest.mark.parametrize("kind,patch", ALL, ids=[p.stem for _, p in ALL])
def test_every_patch_applies_builds_clean_and_is_small(tmp_path, kind, patch):
    app = patched(tmp_path, patch)
    assert any((app / "src" / name).read_bytes() != (REF / "src" / name).read_bytes()
               for name in ("medpanel.c", "mp_pure.c"))
    text = (patch.parent / patch.name).read_text(encoding="ascii")
    changed = [line for line in text.splitlines()
               if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    cap = 100 if patch.stem in NEW else (20 if kind == "mutant" else 70)
    assert 1 <= len(changed) <= cap, (patch.stem, len(changed))
    added = [line[1:] for line in changed if line.startswith("+")]
    assert all("__arm__" not in line and "#if" not in line for line in added), patch.stem
    assert all("/*" not in line and "//" not in line for line in added), patch.stem
    stub = tmp_path / "stub/zephyr/kernel.h"  # irq_edges takes the kernel's interrupt lock
    stub.parent.mkdir(parents=True)
    stub.write_text("unsigned int irq_lock(void);\nvoid irq_unlock(unsigned int key);\nvoid k_yield(void);\n")
    for name in ("medpanel.c", "mp_pure.c"):
        compile_result = subprocess.run(
            ["cc", "-std=c11", "-O0", "-Wall", "-Wextra", "-Werror",
             f"-I{ROOT / 'firmware/include'}", f"-I{tmp_path / 'stub'}", "-c", str(app / "src" / name),
             "-o", str(tmp_path / (name + ".o"))],
            capture_output=True, text=True)
        assert compile_result.returncode == 0, (patch.stem, name, compile_result.stderr)
    touches_pure = "src/mp_pure.c" in text
    assert touches_pure == (patch.stem in HOST_SUITE_FAILS), patch.stem


def test_expected_matches_the_model_at_seeds_1_and_2():
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"),
                              "2")
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == MUTANTS | ALTERNATIVES | INDEPENDENT | {"reference", "starter"} | PATCH_ONLY | NEW
    assert expected.mutants["reference"].declared == "solution"
    assert expected.mutants["starter"].declared == "red-team"
    assert INDEPENDENT and all(expected.mutants[name].declared == "solution" for name in INDEPENDENT)
    assert set(expected.mutants["starter"].always) == STARTER_FAILS
    assert expected.mutants["jump_to_nowhere"].always == {"run-completes"}
    assert expected.mutants["jump_to_nowhere"].sometimes == set()
    for name in sorted(NEW):
        row = expected.mutants[name]
        assert set(row.always) == NEW_FAILS[name], name
        assert set(row.sometimes) == set(), name
        assert row.declared == ("red-team" if name in ("claims_plan", "claims_l2", "does_nothing") else "")
    for name in sorted(MUTANTS):
        fails = []
        for seed in (1, 2):
            plan = panel.draw(2, seed)
            result, _, _ = panel.evaluate(panel.fly(plan, name), plan)
            fails.append({c for c, why in result.items() if why})
        always = fails[0] & fails[1]
        sometimes = fails[0] ^ fails[1]
        row = expected.mutants[name]
        assert panel.MUTANTS2[name] in always, (name, sorted(always))
        want_always = always | ({"host-tests"} if name in HOST_SUITE_FAILS else set())
        assert set(row.always) == want_always, name
        assert set(row.sometimes) == sometimes, name
    for name in sorted(ALTERNATIVES):
        row = expected.mutants[name]
        assert row.declared == "solution", name
        for seed in (1, 2):
            plan = panel.draw(2, seed)
            result, _, verdict = panel.evaluate(panel.fly(plan, name), plan)
            assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})


def test_host_suite_catches_only_decode_reversed(tmp_path):
    app = patched(tmp_path, MUT_DIR / "decode_reversed.patch")
    bad = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"),
                          str(app / "src/mp_pure.c")], capture_output=True, text=True)
    assert bad.returncode != 0
    assert "16 passed, 5 failed" in bad.stdout
    good = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"),
                           str(REF / "src/mp_pure.c")], capture_output=True, text=True)
    assert good.returncode == 0
    assert "21 cases, 21 passed, 0 failed" in good.stdout
