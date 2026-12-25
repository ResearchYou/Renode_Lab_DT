"""The verdict on firmware compiled for this computer, and on logs that are not a whole run."""

import re
import shutil
import subprocess
from pathlib import Path

import checks
import host_twin
import local_suite
import pytest
from vault_plan import Plan

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference/firmware-l1"


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    return host_twin.build(REFERENCE, tmp_path_factory.mktemp("ref"))


def variant(tmp_path, name, old, new):
    tree = Path(shutil.copytree(REFERENCE, tmp_path / "tree"))
    path = tree / "src" / name
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))
    return host_twin.build(tree, tmp_path)


def failed(library, seed):
    return {f.id for f in host_twin.judge(library, seed) if not f.ok}


def test_the_reference_passes_every_seed(reference):
    for seed in range(1, 201):
        assert failed(reference, seed) == set(), seed
    assert local_suite.run(REFERENCE)[1] == []


def test_another_correct_solution_passes(tmp_path):
    tree = ROOT / "accepted/l1/another_way"
    library = host_twin.build(tree, tmp_path)
    for seed in range(1, 51):
        assert failed(library, seed) == set(), seed
    assert local_suite.run(tree)[1] == []


@pytest.mark.parametrize("name,old,new,check", [
    ("lock.c", "BOLT_MS 5000", "BOLT_MS 4710", None), ("lock.c", "BOLT_MS 5000", "BOLT_MS 4690", "bolt"),
    ("lock.c", "BOLT_MS 5000", "BOLT_MS 5290", None), ("lock.c", "BOLT_MS 5000", "BOLT_MS 5310", "bolt"),
    ("policy.c", "LOCKOUT_MS 30000", "LOCKOUT_MS 29710", None), ("policy.c", "LOCKOUT_MS 30000", "LOCKOUT_MS 29690", "lockout"),
    ("policy.c", "LOCKOUT_MS 30000", "LOCKOUT_MS 30490", None), ("policy.c", "LOCKOUT_MS 30000", "LOCKOUT_MS 30510", "lockout"),
])
def test_both_sides_of_a_limit(tmp_path, name, old, new, check):
    library = variant(tmp_path, name, old, new)
    for seed in range(1, 6):
        found = failed(library, seed)
        assert (check in found) if check else not found


def test_a_failure_names_what_was_expected(tmp_path):
    library = variant(tmp_path, "policy.c", "FREE_TRIES 5", "FREE_TRIES 6")
    finding = next(f for f in host_twin.judge(library, 3) if f.id == "lockout")
    assert (finding.expected, finding.actual) == ("LOCKED", "OPEN") and finding.at and "5 wrong before it" in finding.detail


def test_a_log_that_is_not_the_whole_script_is_void(reference):
    plan = Plan(4)
    log = host_twin.log(reference, plan)
    checks.read(plan, log)
    last_entry = max(i for i, line in enumerate(log) if line.startswith("ENTRY"))
    for bad in (log[:-1], log[:last_entry] + log[last_entry + 1:], log[1:], [], log[:50] + ["RESULT x"] + log[50:], log[:50] + ["GIFT 1"] + log[50:]):
        with pytest.raises(checks.EvidenceError):
            checks.read(plan, bad)
    with pytest.raises(checks.EvidenceError):
        checks.read(Plan(5), log)


def test_extra_and_missing_answers(reference):
    plan = Plan(4)
    log = host_twin.log(reference, plan)
    boot = next(i for i, line in enumerate(log) if line.startswith("POWER"))
    stray = checks.judge(checks.read(plan, log[:boot + 1] + [f"RESULT {log[boot].split()[1]} 0 1 -1 -1"] + log[boot + 1:]))
    assert [f.id for f in stray if not f.ok] == ["answers"]
    results = [i for i, line in enumerate(log) if line.startswith("RESULT")]
    lost = checks.judge(checks.read(plan, log[:results[2]] + log[results[2] + 1:]))
    assert "answers" in [f.id for f in lost if not f.ok]


def test_leak_is_the_difference_per_place(reference):
    """One instruction more when digit 6 is the only wrong one, under a drift with the journal and a cost of the position."""
    plan = Plan(9)
    entries = {e.n: e for e in plan.entries}
    out = []
    for line in host_twin.log(reference, plan):
        w = line.split()
        if w[0] == "RESULT":
            e = entries[int(w[2])]
            first = e.cycle >= 0 and entries[e.n - 1].cycle != e.cycle
            w[4] = str(700 + 23 * e.n + 40 * first + (e.wrong_at == 5) + 500 * (e.n % 61 == 0))
        out.append(" ".join(w))
    assert checks.leak(checks.read(plan, out)) == {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1}


@pytest.mark.parametrize("level,page", [(1, "ide/problem/problem.md"), (2, "levels/2/problem/problem.md")])
def test_every_message_term_is_in_the_statement(level, page):
    text = (ROOT / page).read_text()
    assert set(re.findall(r"^\| `([a-z-]+)` \| \d \|", text, re.M)) == set(checks.ids(level))
    points = dict(re.findall(r"^\| `([a-z-]+)` \| (\d) \|", text, re.M))
    assert {k: int(v) for k, v in points.items()} == {k: checks.TABLE[k][1] for k in checks.ids(level)}


def test_starter_builds_on_the_host_and_its_suite_is_red(tmp_path):
    count, bad = local_suite.run(ROOT / "firmware")
    assert 0 < len(bad) < count
    host_twin.build(ROOT / "firmware", tmp_path)
    assert subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh")], capture_output=True).returncode == 1
    assert subprocess.run(["bash", str(REFERENCE / "tests/run.sh")], capture_output=True).returncode == 0
