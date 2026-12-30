"""Level 2: the stimulus at a turnover, the oracle for an entry the power took, and the verdict on whole firmwares."""

import random
import re

import checks
import host_twin
import local_suite
import predict
import pytest
import suite
from vault_plan import EMPTY, MANAGER, MS, TAMPER, Plan

PLANS = [Plan(seed, 2) for seed in range(1, 201)]
ROOT = predict.ROOT


def test_the_plan_is_what_the_statement_says():
    for plan in PLANS:
        names = [name for name, _ in plan.phases]
        assert names[:2] == ["visits", "analyser"] and names.count("turnover") == 7 and names.count("append") == 6 and len(names) == 34
        assert names.count("tamper") == 1 and names.count("tamper-turnover") == 3 and names.count("change") == 7 and names.count("pins-turnover") == 5
        assert MANAGER in plan.pins
        rows = [e for e in plan.entries if e.cycle >= 0]
        assert len(rows) == 280 and sum(e.wrong_at == EMPTY for e in rows) == 20 and sum(e.wrong_at in range(6) for e in rows) == 120
        assert all((e.wrong_at == EMPTY) == (e.slot not in plan.pins) for e in rows)
        assert plan.end < 600_000 * MS and len(plan.entries) == plan.entries[-1].n


def test_conditional_entries_follow_one_cut_only():
    """After any cut the alternatives are typed at the same times, so none can overlap another phase."""
    for plan in PLANS[:20]:
        starts = [t for _, t in plan.phases] + [plan.end]
        for e in plan.entries:
            if e.when.startswith("after"):
                cause = plan.entries[int(e.when[5:]) - 1]
                assert cause.when == "fill" and cause.phase.endswith("turnover") and e.t - cause.t >= 1000 * MS
                assert not any(cause.t < s <= e.t for s in starts)


@pytest.fixture(scope="module", params=["reference", "two_records", "slow", "copy_all", "mirrored", "page_of_15"])
def correct(request, tmp_path_factory):
    work = tmp_path_factory.mktemp(request.param)
    tree = ROOT / "reference/firmware-l2" if request.param == "reference" else predict.patched(request.param, work, 2)
    return tree, host_twin.build(tree, tmp_path_factory.mktemp("lib"), 2)


def test_correct_firmware_passes_every_seed(correct):
    tree, library = correct
    assert local_suite.run(tree, level=2)[1] == []
    for seed in range(1, 41):
        assert not [f for f in host_twin.judge(library, seed, 2) if not f.ok], seed


def test_the_suite_asks_only_for_pins_that_exist():
    for seed in range(20):
        changed = [c.args[1] for c in suite.cases(random.Random(seed), 2) if c.call == "pin_change"]
        assert len(changed) > 400 and all(re.fullmatch("[0-9]{6}", f"{pin:06x}") for pin in changed)


@pytest.mark.parametrize("kept,right", [((1, 1), {13}), ((1, 0), {12, 13}), ((0, 0), {11, 12})])
def test_what_a_cut_may_leave_follows_from_the_append_it_hit(kept, right):
    row = suite._Appends()
    assert all(row.returned((k,)) for k in kept)
    assert {v for v in range(20) if row.newest(11, 12, 13)((v,))} == right


def test_a_suite_that_lost_an_answer_passes_nothing():
    row = suite._Appends()
    row.returned((1,))
    assert not any(row.newest(11, 12, 13)((v,)) for v in (11, 12, 13)) and not row.returned((7,))


def test_messages_say_what_was_expected(tmp_path):
    """Six personas could not tell from pv10's messages what a failure was about."""
    said = local_suite.run(ROOT / "levels/2/firmware", level=2)[1]
    assert said and all("expected" in line for line in said), said[:3]
    tree = predict.patched("tamper_ram", tmp_path, 2)
    library = host_twin.build(tree, tmp_path, 2)
    found = next(f for f in host_twin.judge(library, 1, 2) if f.id == "tamper")
    assert not found.ok and re.search(r"; the lid opened for 25 ms or longer at \d+\.\d{3} s, and the power went \d+ ms after it opened",
                                      found.detail), found.detail


def test_every_cut_happens_in_a_run_of_the_reference(correct):
    _, library = correct
    log = host_twin.log(library, Plan(3, 2))
    cuts = [line.split()[2] for line in log if line.startswith("CUT")]
    assert cuts.count("erase") >= 4 and cuts.count("program") >= 16 and cuts.count("pull") == 1
    assert sum(line.startswith("ERASE") and line.endswith(" 1") for line in log) == cuts.count("erase")


def test_wear_is_counted_from_erase_to_erase_of_each_page():
    """Where the phase begins and ends inside a page does not count (exactly 15 for each erase failed at 10 of 10 seeds)."""
    for offset in range(15):
        entries = list(range(0, 4000, 10))
        turns = [(10 * i + 1, i // 15 % 2) for i in range(offset, 400, 15)]
        assert checks.entries_per_erase(entries, turns) == pytest.approx(15)
        both = [(10 * i + 1 + page, page) for i in range(offset, 400, 32) for page in (0, 1)]
        assert checks.entries_per_erase(entries, both) == pytest.approx(16)
        assert checks.entries_per_erase(entries, [(10 * i + 1, 0) for i in range(offset, 400, 14)]) == pytest.approx(14)
    assert checks.entries_per_erase([1, 2, 3], [(2, 0)]) == 3
    assert checks.entries_per_erase([10], [(11, 0), (12, 0)]) == 0


@pytest.mark.parametrize("name,wear", [("mirrored", 16), ("page_of_15", 15), ("page_of_14", 14)])
def test_the_wear_of_a_layout_is_the_same_at_every_seed(name, wear, tmp_path):
    (tmp_path / "lib").mkdir()
    library = host_twin.build(predict.patched(name, tmp_path, 2), tmp_path / "lib", 2)
    for seed in range(1, 21):
        found = next(f for f in host_twin.judge(library, seed, 2) if f.id == "wear")
        assert found.margins[0].worst == pytest.approx(wear) and found.ok == (wear >= 15), (seed, found.detail)


def test_the_starter_fails_what_level_2_adds(tmp_path):
    starter = ROOT / "levels/2/firmware"
    library = host_twin.build(starter, tmp_path, 2)
    for seed in range(1, 11):
        assert {f.id for f in host_twin.judge(library, seed, 2) if not f.ok} == {"journal-cuts", "tamper", "pin-change", "wear"}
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


def test_the_lid_bounces_or_is_open_for_a_tampering():
    for plan in PLANS:
        for lid in plan.lids:
            assert len(lid.times) % 2 == 1  # it ends closed
            assert all(t <= 5 * MS or t >= TAMPER for t in lid.times[::2]) and min(lid.times) >= 1 * MS
            assert not any(lid.t <= e.t < lid.t + sum(lid.times) + 50 * MS for e in plan.entries)
        trains = [lid.times for lid in plan.lids if max(lid.times[::2]) <= 5 * MS]
        assert len(trains) == 2 and any(TAMPER // MS in [t // MS for t in lid.times] for lid in plan.lids if lid.phase == "tamper")


def test_everything_is_planned_on_a_tick_of_the_front():
    """In run pv07-l2-first entries planned 5 ms after a tick came 5 ms late: the log was right and the run void."""
    for plan in PLANS:
        assert not any(int(line.split()[0]) % 10_000 for line in plan.text().splitlines() if line[0].isdigit())


def test_after_a_change_exactly_one_pin_opens(tmp_path):
    """The reference's log of a change that was cut, with the other PIN opened too: both PINs in force is as wrong as none."""
    plan = Plan(3, 2)
    lines = host_twin.log(host_twin.build(ROOT / "reference/firmware-l2", tmp_path, 2), plan)
    cut = next(e for e in plan.entries if e.new and e.cut == "op3")
    tries = [e.n for e in plan.entries[cut.n:cut.n + 4]]
    answers = {int(w[2]): (i, w[3]) for i, w in enumerate(map(str.split, lines)) if w[0] == "RESULT"}
    assert cut.n not in answers and sorted(answers[n][1] for n in tries) == ["1", "1", "2", "2"]
    for value in "12":
        both = list(lines)
        for n in tries:
            w = both[answers[n][0]].split()
            w[3] = value
            both[answers[n][0]] = " ".join(w)
        assert "pin-change" in {f.id for f in checks.judge(checks.read(plan, both)) if not f.ok}


def test_a_lid_that_did_not_move_as_planned_is_void(tmp_path):
    plan = Plan(3, 2)
    lines = host_twin.log(host_twin.build(ROOT / "reference/firmware-l2", tmp_path, 2), plan)
    i = next(i for i, line in enumerate(lines) if line.startswith("LID"))
    with pytest.raises(checks.EvidenceError):
        checks.read(plan, lines[:i] + lines[i + 1:])


@pytest.mark.parametrize("level", [1, 2])
def test_the_pack_holds_every_row_of_expected(level, tmp_path):
    import pack
    from labkit.matrix import parse_expected

    count = pack.write_pack(level, tmp_path / "pack", (13,))
    rows = [line.split("\t") for line in (tmp_path / "pack/ROWS.tsv").read_text().splitlines()]
    assert len(rows) == count and all((tmp_path / "pack" / tree / "src/main.c").is_file() for _, tree, _ in rows)
    expected = parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), str(level))
    assert {label.split("@")[0] for label, _, _ in rows} == set(expected.mutants) | {"reference", "starter"}
