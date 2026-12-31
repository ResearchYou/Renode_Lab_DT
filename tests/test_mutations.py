"""The PartiSafe mutants, red team, accepted alternatives and independent designs as C: the lists
are the model's plus the three extras of D2, every patch applies with patch -p1 from its level's
reference and changes one of the participant's two files, EXPECTED names exactly the designs and
matches the model at seeds 1 and 2, the grader's host suite verdict on every patched ps_pure.c
equals EXPECTED, and the packs of tests/pack_rows.py hold the rows of D4/D5."""
import importlib.util
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/native"), str(KIT)]

import parti  # noqa: E402
import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

MUTANTS = {level: set(parti.MUTANTS[level]) for level in (1, 2)}
RED_TEAM = set(parti.RED_TEAM)
ALTERNATIVES = {level: set(parti.ALTERNATIVES[level]) for level in (1, 2)}
PATCH_ONLY = {"jump_to_nowhere", "spin", "poll_yield", "poll_sleep"}
BUSY_ROWS = {"spin": {"run-completes"}, "poll_yield": {"run-completes"}}
SILENT = "silent"
ARM = {
    1: {"arm_region_one_size_up": "region_one_size_up", "arm_classify_other": "report_wrong_kind"},
    2: {"arm_classify_other": "report_wrong_kind", "arm_no_quarantine": "no_quarantine"},
}
HOST_SUITE_FAILS = {
    1: {"region_round_down", "region_one_size_up", "report_wrong_kind"},
    2: {"quarantine_at_four", "faults_counted_for_ever"},
}
# checks the model and the twin differ on, for the reasons in docs/SPEC-DELTA-pb08.md
MODEL_EXTRA = {1: {"region_round_down": {"report"}}, 2: {}}
TWIN_EXTRA = {1: {}, 2: {"deadline_20ms": {"backoff", "quarantine", "report", "unprivileged",
                                           "wall-write"}}}
INDEPENDENT = {level: {p.name for p in (ROOT / f"reference/independent-l{level}").iterdir()}
               for level in (1, 2)}
HALF_DONE = {1: set(), 2: {"pure_functions_only"}}  # the level's untouched supervisor.c; at level 1 that is `silent`
DESIGNS = {level: (MUTANTS[level] | set(ARM[level]) | PATCH_ONLY | {SILENT} | HALF_DONE[level] | RED_TEAM)
           for level in (1, 2)}


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env, **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def names(folder, patterns=("*.patch",)):
    out = set()
    for pattern in patterns:
        out |= {p.stem for p in (ROOT / folder).glob(pattern)}
    return out


def patched(tmp_path, level, patch):
    app = tmp_path / f"app-{level}-{patch.stem}"
    shutil.copytree(ROOT / f"reference/firmware-l{level}", app)
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app


def all_patches(level):
    out = [("trusted/mutations", p) for p in sorted((ROOT / f"trusted/mutations/l{level}").glob("*.patch"))]
    out += [("reference/alternatives", p)
            for p in sorted((ROOT / f"reference/alternatives-l{level}").glob("*.patch"))]
    return out


def host_suite_fails(tmp_path, level, pure_path):
    work = tmp_path / f"host-{level}-{pure_path.parent.parent.name}-{pure_path.parent.name}"
    work.mkdir(parents=True)
    done = subprocess.run(
        ["cc", "-std=gnu11", "-O1", "-Wall", f"-DPS_LEVEL={level}",
         f"-I{ROOT / 'firmware/include'}", f"-I{KIT / 'labkit/native'}",
         "-o", str(work / "producer"), str(ROOT / "trusted/native/driver.c"), str(pure_path)],
        capture_output=True, text=True)
    assert done.returncode == 0, (pure_path, done.stdout, done.stderr)
    for draw in range(3):
        cases = suite.cases(random.Random(8000 + draw), level)
        if not hostjudge.judge(NoBox(work), cases).ok:
            return True
    return False


@pytest.mark.parametrize("level", (1, 2))
def test_the_lists_are_the_models(level):
    assert names(f"trusted/mutations/l{level}") == DESIGNS[level]
    assert names(f"reference/alternatives-l{level}") == ALTERNATIVES[level]
    assert INDEPENDENT[level]
    assert not (set(ARM[level]) & MUTANTS[level])
    assert not (DESIGNS[level] & ALTERNATIVES[level])


@pytest.mark.parametrize("level,folder,patch", [
    (level, folder, p)
    for level in (1, 2)
    for folder, folder_path in (("trusted/mutations", f"trusted/mutations/l{level}"),
                                ("reference/alternatives", f"reference/alternatives-l{level}"))
    for p in sorted((ROOT / folder_path).glob("*.patch"))
], ids=lambda x: x.name if isinstance(x, Path) else str(x))
def test_every_patch_applies_and_changes_one_of_the_two_files(tmp_path, level, folder, patch):
    app = patched(tmp_path, level, patch)
    assert any((app / "src" / name).read_bytes()
               != (ROOT / f"reference/firmware-l{level}/src" / name).read_bytes()
               for name in ("ps_pure.c", "supervisor.c"))
    headers = [line for line in patch.read_text(encoding="ascii").splitlines()
               if line.startswith(("--- ", "+++ "))]
    assert headers
    for line in headers:
        assert line.split("\t")[0].split()[1] in ("a/src/ps_pure.c", "b/src/ps_pure.c",
                                                 "a/src/supervisor.c", "b/src/supervisor.c"), (patch, line)


@pytest.mark.parametrize("level", (1, 2))
def test_expected_names_and_sets(tmp_path, level):
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), str(level))
    assert expected.host_suite == {"host-tests"}
    assert set(expected.mutants) == (DESIGNS[level] | ALTERNATIVES[level] | INDEPENDENT[level]
                                     | {"reference", "starter"})
    assert expected.mutants["reference"].declared == "solution"
    assert {n for n, row in expected.mutants.items() if row.declared == "red-team"} == RED_TEAM | {"starter"}
    assert expected.mutants["starter"].always == {"host-tests"}
    assert expected.mutants["jump_to_nowhere"].always == {"run-completes"}
    assert expected.mutants["jump_to_nowhere"].sometimes == set()
    for name, want in BUSY_ROWS.items():
        assert expected.mutants[name].always == want and expected.mutants[name].sometimes == set(), name
    assert expected.mutants["poll_sleep"].declared == "solution"
    assert not expected.mutants["poll_sleep"].always and not expected.mutants["poll_sleep"].sometimes
    for folder in (f"reference/alternatives-l{level}", f"reference/independent-l{level}"):
        for design in (set(names(folder)) if "alternatives" in folder else INDEPENDENT[level]):
            assert expected.mutants[design].declared == "solution", design
    for level_designs in (MUTANTS[level] | set(ARM[level]) | PATCH_ONLY | {SILENT} | HALF_DONE[level] | RED_TEAM,):
        for name in sorted(level_designs):
            row = expected.mutants[name]
            assert ("host-tests" in row.always) == (name in HOST_SUITE_FAILS[level]), name
            if name == "jump_to_nowhere" or name in BUSY_ROWS or name == "poll_sleep" or name in HALF_DONE[level]:
                continue
            if name in ARM[level]:
                model_name = ARM[level][name]
            else:
                model_name = name
            fails = []
            for seed in (1, 2):
                plan = parti.draw(level, seed)
                if name == "arm_classify_other":
                    pol = parti.Policy(report_kind=False)
                elif name == "arm_no_quarantine":
                    pol = parti.Policy(quarantine=False)
                else:
                    pol = parti.policies(level)[model_name]
                result = parti.evaluate(parti.fly(plan, pol), plan)
                fails.append({c for c, w in result.items() if w})
            fails = [f - MODEL_EXTRA[level].get(name, set()) | TWIN_EXTRA[level].get(name, set())
                     for f in fails]
            always = fails[0] & fails[1]
            sometimes = fails[0] ^ fails[1]
            assert set(row.always) - {"host-tests"} == always, (name, sorted(always))
            assert set(row.sometimes) == sometimes, name


@pytest.mark.parametrize("level", (1, 2))
def test_host_suite_on_every_patched_pure_matches_expected(tmp_path, level):
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(encoding="ascii"), str(level))
    for i, (folder, patch) in enumerate(all_patches(level)):
        app = patched(tmp_path / str(i), level, patch)
        fails = host_suite_fails(tmp_path / str(i), level, app / "src/ps_pure.c")
        assert fails == ("host-tests" in expected.mutants[patch.stem].always), patch.stem
    for design in sorted(INDEPENDENT[level]):
        fails = host_suite_fails(tmp_path, level,
                                 ROOT / f"reference/independent-l{level}/{design}/ps_pure.c")
        assert not fails, design
    assert not host_suite_fails(tmp_path / "ref", level, ROOT / f"reference/firmware-l{level}/src/ps_pure.c")
    starter = ROOT / ("firmware/src/ps_pure.c" if level == 1 else "levels/2/firmware/src/ps_pure.c")
    assert host_suite_fails(tmp_path / "starter", level, starter)


def load_pack_rows():
    spec = importlib.util.spec_from_file_location("pack_rows", ROOT / "tests/pack_rows.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rows_of(pack):
    return [line.split("\t") for line in (pack / "ROWS.tsv").read_text(encoding="ascii").splitlines()
            if line.strip()]


@pytest.mark.parametrize("level", (1, 2))
def test_the_pack_rows_are_the_matrix_and_calibration(tmp_path, level):
    pr = load_pack_rows()
    cal = tmp_path / f"cal-{level}"
    assert pr.main(["--level", str(level), "--part", "calibration", "--out", str(cal)]) == 0
    cal_rows = rows_of(cal)
    cal_names = {1: "report_no_address", 2: "no_back_off"}[level]
    assert [r[0] for r in cal_rows] == ["reference@s1", "starter@s1", f"{cal_names}@s1"]
    assert cal_rows[0][2] == "PS_SEED=1 PS_RUN_ANYWAY=1"
    assert cal_rows[1][2] == "PS_SEED=1"
    assert cal_rows[2][2] == "PS_SEED=1 PS_RUN_ANYWAY=1"
    assert (cal / "starter/src/supervisor.c").read_bytes() == \
        (ROOT / pr.STARTER[level] / "src/supervisor.c").read_bytes()

    pack = tmp_path / f"matrix-{level}"
    assert pr.main(["--level", str(level), "--part", "matrix", "--out", str(pack)]) == 0
    rows = rows_of(pack)
    designs = sorted(DESIGNS[level] | ALTERNATIVES[level] | INDEPENDENT[level])
    assert [r[0] for r in rows[:3]] == ["reference@s1", "reference@s2", "reference@s1-again"]
    assert rows[-1][0] == "starter@s1"
    assert len(rows) == 4 + 2 * len(designs)
    assert {r[0] for r in rows[3:-1]} == {f"{n}@s{s}" for n in designs for s in (1, 2)}
    by_label = {r[0]: r for r in rows}
    for r in rows:
        label, tree, env = r
        if label.startswith("starter@"):
            assert env == "PS_SEED=1" and "PS_RUN_ANYWAY" not in env
        else:
            assert "PS_RUN_ANYWAY=1" in env
            assert f"PS_SEED={label.rsplit('@s', 1)[1].split('-')[0]}" in env
        assert tree.startswith("base=base overlay=")
    assert by_label["reference@s1-again"][2] == by_label["reference@s1"][2]
    for name in designs:
        assert (pack / name / "src/ps_pure.c").is_file()
        assert (pack / name / "src/supervisor.c").is_file()

    only = tmp_path / f"only-{level}"
    assert pr.main(["--level", str(level), "--part", "matrix", "--only",
                    "one_looping_thread", "--out", str(only)]) == 0
    assert [r[0] for r in rows_of(only)] == ["one_looping_thread@s1", "one_looping_thread@s2"]