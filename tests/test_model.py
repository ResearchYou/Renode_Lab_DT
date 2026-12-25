"""The plan and the Python twin of GridClock: what the stimulus promises, and that a replay is exact."""

import gzip
import json
from pathlib import Path

import checks
import pytest
from gs_plan import CONGESTION, DT, FIELDS, KINDS, LOSS_FROM, MS, S, Plan
from gs_twin import FRAC, GridClock, replay

SEEDS = range(1, 21)
FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]


def plans(level):
    return [Plan(seed, seed % 3, level) for seed in SEEDS]


@pytest.mark.parametrize("level", [1, 2])
def test_at_most_two_of_eight_consecutive_messages_wait(level):
    for plan in plans(level):
        for way in ("q_ms", "q_sm"):
            for used in (plan.exchanges, [e for e in plan.exchanges if not (e.lost_fu or e.lost_resp)]):
                late = [getattr(e, way) > 0 for e in used]
                assert max(sum(late[i:i + 8]) for i in range(len(late))) == (2 if level == 2 else 0)
            assert all(CONGESTION[0] <= e.t < CONGESTION[1] for e in plan.exchanges if getattr(e, way))


@pytest.mark.parametrize("level", [1, 2])
def test_losses_never_come_twice_in_a_row(level):
    for plan in plans(level):
        lost = [e.lost_fu or e.lost_resp for e in plan.exchanges]
        assert any(lost) and not any(a and b for a, b in zip(lost, lost[1:]))
        assert not any(e.lost_fu or e.lost_resp for e in plan.exchanges if e.t < LOSS_FROM)


def test_announce_gaps_and_the_loss_of_the_masters():
    for plan in plans(2):
        times = [f.arrival for f in plan.frames if f.what == "primary" and f.data[0] == 0xB]
        gaps = {round((b - a) / S, 3) for a, b in zip(times, times[1:])}
        assert gaps - {max(gaps)} == {0.5, 1.0} and max(gaps) >= 30
        assert not [f for f in plan.frames if plan.lost + 10 * MS < f.arrival < plan.back]
        assert 44 * S <= plan.lost < 46 * S and plan.back == plan.lost + 20 * S and plan.prim == plan.back + 10 * S


def test_every_kind_of_wrong_message_comes_in_its_window():
    for level in (1, 2):
        for plan in plans(level):
            assert sorted(w.kind for w in plan.wrong) == sorted(KINDS)
            for w in plan.wrong:
                here = [e for e in plan.exchanges if w.start <= e.t < w.end]
                if w.kind.startswith("resp-"):
                    assert here and all(e.kind == w.kind for e in here)
                else:
                    what = {"followup-seq": "repeat"}.get(w.kind, w.kind)
                    each = 1 if w.kind == "followup-seq" else 2
                    assert sum(f.what == what for f in plan.frames) == each * len(here)


def test_a_rogue_is_worse_in_one_field_and_better_in_all_later_ones():
    plan = Plan(3, 0, 2)
    for i, name in enumerate(FIELDS):
        rogue = plan.rogue_grade(name)
        for j, other in enumerate(FIELDS):
            mine, theirs = getattr(plan.grade, other), getattr(rogue, other)
            assert (theirs == mine) if j < i else (theirs > mine) if j == i else (theirs < mine)
    assert plan.primary[:8] < plan.backup[:8]


def test_no_tick_is_a_millisecond_and_no_clock_of_the_chip_is_exact():
    for plan in plans(2):
        assert 10 <= abs(plan.tick_ns - MS) <= 100
        assert 10 <= abs(plan.nvic_hz / 168 - 1_000_000) <= 100


def test_nodes_of_a_run_share_masters_and_windows_but_not_crystals():
    a, b = Plan(5, 0, 2), Plan(5, 1, 2)
    assert (a.primary, a.boot, a.lost, a.wrong, a.rogues) == (b.primary, b.boot, b.lost, b.wrong, b.rogues)
    assert a.osc != b.osc and a.own != b.own and a.tick_ns != b.tick_ns


def test_skipping_quiet_ticks_changes_nothing():
    """The twin adds up ticks in which nothing happens; one at a time gives the same logs."""
    plan = Plan(9, 1, 1)
    fast = GridClock(plan).run(lambda k: None)
    slow = GridClock(plan)
    while slow.k < slow.ticks:
        slow._tick()
    assert slow.truth == fast.truth[:-1] and slow.events == fast.events[:-1]


def test_the_clock_error_is_the_integral_of_the_rate():
    plan = Plan(4, 2, 1)
    clock = GridClock(plan).run(lambda k: None)
    exact = plan.err0 * FRAC + sum(plan.osc[i] * DT for i in range(8 * 39))
    at = next(line for line in clock.truth[1:] if int(line.split(",")[0]) >= 39 * S).split(",")
    assert abs(int(at[1]) - exact // FRAC) < 60_000 * 11 // 1000 + 1000


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("*.gz")) or [None], ids=lambda p: p.name if p else "none")
def test_the_twin_reproduces_what_renode_wrote(path):
    """Logs of GridClock.cs from the cluster: name <level>-<seed>-<node>.gz, truth and events in one file."""
    if path is None:
        pytest.skip("no logs of a Renode run in tests/fixtures yet")
    level, seed, node = map(int, path.name.split(".")[0].split("-"))
    truth, _, events = gzip.decompress(path.read_bytes()).decode("ascii").partition("\f")
    twin = replay(Plan(seed, node, level), events.splitlines())
    assert twin.truth == truth.splitlines()
    assert twin.events == events.splitlines()


def test_margins_name_every_check_and_leave_a_quarter():
    """docs/margins.json is written by tests/margins.py; this holds it to the limits of today."""
    document = json.loads((ROOT / "docs/margins.json").read_text())
    for level in (1, 2):
        ids = {ident for ident, row in checks.TABLE.items() if row[level]}
        rows = [row for row in document["margins"] if row["level"] == level]
        assert {row["check"] for row in rows} | set(document["not_numeric"]) == ids
        assert all(row["margin"] >= 0.25 for row in rows)
    assert {r["limit"] for r in document["margins"] if r["check"] == "recovery"} == {checks.RECOVER_BY / checks.S}
    assert {r["limit"] for r in document["margins"] if r["check"] == "request-rate"} == set(checks.REQUESTS)


def test_every_check_has_its_row_of_evidence():
    page = (ROOT / "docs/INSTRUCTOR.md").read_text().partition("## Evidence")[2].partition("\n## ")[0]
    rows = [line.split("|")[1:4] for line in page.splitlines() if line.startswith("| `")]
    assert [row[0].strip(" `") for row in rows] == list(checks.TABLE)
    assert all(row[2].strip().startswith("No") for row in rows)


def test_hints_are_numbered_and_at_least_eight():
    heads = [line for line in (ROOT / "docs/hints.md").read_text().splitlines() if line.startswith("## Hint ")]
    assert len(heads) >= 8 and [int(h.split()[2].rstrip(":")) for h in heads] == list(range(1, len(heads) + 1))
