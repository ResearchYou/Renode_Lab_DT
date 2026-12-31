"""bn08: D1 one deferred limit of 6 at both levels, D2 report_first accepted at both levels, and
every level 1 wrong row still caught at seeds 1 and 2 on the new plan."""
import pytest

import bus


def test_one_deferred_limit_for_both_levels():
    assert bus.V_DEFERRED_TOKENS == 6
    assert not hasattr(bus, "V_DEFERRED_TOKENS1")
    row = [r for r in bus.LIMITS if r[0] == "deferred_tokens"]
    assert row == [("deferred_tokens", "max", 6, "tokens ready data waited (counted)")]


def test_report_first_is_an_accepted_alternative_at_both_levels():
    assert "report_first" in bus.ALTS1 and "report_first" in bus.ALTS2


def test_report_first_passes_level_1_on_400_seeds_with_worst_4():
    worst = 0
    for base in (1, 50001):
        for seed in range(base, base + 200):
            plan = bus.draw(1, seed)
            result, meas, verdict = bus.evaluate(bus.fly(1, plan, "report_first"), plan)
            assert verdict == "pass", (seed, {c: w for c, w in result.items() if w})
            worst = max(worst, max(meas.get("deferred_tokens", [0])))
    assert worst == 4


def test_report_first_passes_level_2_on_seeds_1_to_200():
    for seed in range(1, 201):
        plan = bus.draw(2, seed)
        result, _, verdict = bus.evaluate(bus.fly(2, plan, "report_first"), plan)
        assert verdict == "pass", (seed, {c: w for c, w in result.items() if w})


def test_every_level_1_wrong_row_fails_at_seeds_1_and_2():
    assert len(bus.MUTANTS1) == 27
    for name in bus.MUTANTS1:
        for seed in (1, 2):
            plan = bus.draw(1, seed)
            result, _, verdict = bus.evaluate(bus.fly(1, plan, name), plan)
            assert verdict == "fail", (name, seed, result)
            assert any(w for w in result.values()), (name, seed)


def test_the_budget_and_the_table_follow_d5():
    import grade
    import table

    assert grade.CPU_BUDGET_S == {1: 50.0, 2: 150.0} == bus.BUDGET
    assert grade.BUSY_LIMIT == bus.BUSY_LIMIT == 0.9
    assert sum(r.weight for r in table.rows(1)) == 38
    assert sum(r.weight for r in table.rows(2)) == 55
    assert table.BY_ID["postponed"].level == 1 and table.BY_ID["deferred"].level == 1
    assert table.BASELINE == {1: ["build", "trusted-inputs"], 2: ["build", "trusted-inputs"]}


def test_two_slow_requests_for_one_point_are_each_counted_from_their_own_read():
    """Level 2, seed 8: the pair asks twice for one point.  A node with one reader answers the
    second request one read later; counted from the first READ that was 20 tokens."""
    plan = bus.draw(2, 8)
    pair = [e["point"] for e in plan["events"] if e["kind"] == "req" and "chain" in e]
    assert len(pair) == 2 and pair[0] == pair[1] >= 0x80
    for names in (("single_reader",), ("report_first", "single_reader")):
        result, meas, verdict = bus.evaluate(bus.Sim(plan, bus.Node(2, names)).run(), plan)
        assert verdict == "pass", (names, {c: w for c, w in result.items() if w})
        assert max(meas["deferred_tokens"]) <= bus.V_DEFERRED_TOKENS
