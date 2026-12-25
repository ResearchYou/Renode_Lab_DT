"""Level 2: the stimulus at a turnover, the oracle for an entry the power took, and the verdict on whole firmwares."""

import checks
import host_twin
import local_suite
import predict
import pytest
from vault_plan import EMPTY, MS, Plan

PLANS = [Plan(seed, 2) for seed in range(1, 201)]
ROOT = predict.ROOT


def test_the_plan_is_what_the_statement_says():
    for plan in PLANS:
        names = [name for name, _ in plan.phases]
        assert names[:2] == ["visits", "analyser"] and names.count("turnover") == 7 and names.count("append") == 6 and len(names) == 18
        rows = [e for e in plan.entries if e.cycle >= 0]
        assert len(rows) == 280 and sum(e.wrong_at == EMPTY for e in rows) == 20 and sum(e.wrong_at in range(6) for e in rows) == 120
        assert all((e.wrong_at == EMPTY) == (e.slot not in plan.pins) for e in rows)
        assert plan.end < 440_000 * MS and len(plan.entries) == plan.entries[-1].n


def test_conditional_entries_follow_one_cut_only():
    """After any cut the alternatives are typed at the same times, so none can overlap another phase."""
    for plan in PLANS[:20]:
        starts = [t for _, t in plan.phases] + [plan.end]
        for e in plan.entries:
            if e.when.startswith("after"):
                cause = plan.entries[int(e.when[5:]) - 1]
                assert cause.when == "fill" and cause.phase == "turnover" and e.t - cause.t >= 1000 * MS
                assert not any(cause.t < s <= e.t for s in starts)


@pytest.fixture(scope="module", params=["reference", "two_records", "slow"])
def correct(request, tmp_path_factory):
    work = tmp_path_factory.mktemp(request.param)
    tree = ROOT / "reference/firmware-l2" if request.param == "reference" else predict.patched(request.param, work, 2)
    return tree, host_twin.build(tree, tmp_path_factory.mktemp("lib"), 2)


def test_correct_firmware_passes_every_seed(correct):
    tree, library = correct
    assert local_suite.run(tree, level=2)[1] == []
    for seed in range(1, 41):
        assert not [f for f in host_twin.judge(library, seed, 2) if not f.ok], seed


def test_every_cut_happens_in_a_run_of_the_reference(correct):
    _, library = correct
    log = host_twin.log(library, Plan(3, 2))
    cuts = [line.split()[2] for line in log if line.startswith("CUT")]
    assert cuts.count("erase") == 2 and cuts.count("program") >= 9
    assert sum(line.startswith("ERASE") and line.endswith(" 1") for line in log) == 2


def test_the_starter_fails_what_level_2_adds(tmp_path):
    starter = ROOT / "levels/2/firmware"
    library = host_twin.build(starter, tmp_path, 2)
    for seed in range(1, 11):
        assert {f.id for f in host_twin.judge(library, seed, 2) if not f.ok} == {"journal-cuts", "wear"}
    assert local_suite.run(starter, level=2)[1]


def test_an_entry_the_power_took_may_count_or_not(tmp_path):
    """Four wrong, the fifth is cut before its answer: after that both LOCKED and WRONG are right, and then only one of them."""
    library = host_twin.build(ROOT / "reference/firmware-l2", tmp_path, 2)
    plan = Plan(3, 2)
    lines = host_twin.log(library, plan)
    run = checks.read(plan, lines)
    gone = [s for s in run.seen if s.gone]
    assert gone and all(not s.answers for s in gone)
    # Forget one shown answer: the same log with a right PIN opened where five wrong ones came before.
    i = next(i for i, line in enumerate(lines) if line.startswith("RESULT") and line.split()[3] == "3"
             and plan.entries[int(line.split()[2]) - 1].phase == "append")
    words = lines[i].split()
    words[3] = "1"
    failed = {f.id for f in checks.judge(checks.read(plan, [*lines[:i], " ".join(words), *lines[i + 1:]])) if not f.ok}
    assert "journal-cuts" in failed


def test_a_log_with_a_missing_entry_is_void(tmp_path):
    plan = Plan(3, 2)
    lines = host_twin.log(host_twin.build(ROOT / "reference/firmware-l2", tmp_path, 2), plan)
    for when in ("fill", "after", "-"):
        i = next(i for i, line in enumerate(lines) if line.startswith("ENTRY") and plan.entries[int(line.split()[2]) - 1].when.startswith(when)
                 and plan.entries[int(line.split()[2]) - 1].phase == "turnover")
        with pytest.raises(checks.EvidenceError):
            checks.read(plan, lines[:i] + lines[i + 1:])


def test_a_place_that_lost_all_cycles_of_one_order_to_turnovers(tmp_path):
    """Seed 2147: at each of the five ABBA cycles for digit 4 the reference changes the page, which costs something."""
    plan = Plan(2147, 2)
    lines = host_twin.log(host_twin.build(ROOT / "reference/firmware-l2", tmp_path, 2), plan)
    assert set(checks.leak(checks.read(plan, lines)).values()) == {0}
    slower = []
    for line in lines:  # one instruction more when digit 4 is the only wrong one, and a cost of the position in the cycle
        w = line.split()
        if w[0] == "RESULT":
            e = plan.entries[int(w[2]) - 1]
            first = e.cycle >= 0 and plan.entries[e.n - 2].cycle != e.cycle
            w[4] = str(int(w[4]) + (e.wrong_at == 3) + 40 * first)
        slower.append(" ".join(w))
    assert checks.leak(checks.read(plan, slower)) == {place: float(place == 3) for place in range(7)}
