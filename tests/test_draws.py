"""The drawn requests of all three levels, the twin combinations, and the red-team trees."""

from __future__ import annotations

import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import draws
import judge
import judge4
import pytest
import token_script as ts
import token_script2 as ts2
import token_script4 as ts4
import twin

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests" / "mutations"


def _check_sequences(requests: list[ts.Request]) -> None:
    first = requests[0].seq
    by_label = {r.label: r for r in requests if r.drawn_after is None}
    repeats = [r for r in requests if r.repeats_seq]
    assert len(repeats) == 2
    assert len({id(r) for r in repeats}) == 2
    for number, request in enumerate(requests):
        if request.fault == "same_seq":
            assert request.label == "REPLAY_SAME_SEQ"
            assert request.seq == by_label["AUTH_102"].seq
        elif request.repeats_seq:
            assert request.drawn_after is not None
            assert request.seq == by_label[request.source].seq
        else:
            assert request.seq == (first + number) & 0xFF, request.label


def _check_drawn_in_ring(requests: list[ts.Request], following_printed: bool) -> None:
    ring: list[ts.Request] = []
    printed_seen = 0
    drawn: list[ts.Request] = []
    for request in requests:
        if request.drawn_after is None:
            if request.is_auth and request.expected == "OK":
                ring = (ring + [request])[-ts.RING_SIZE:]
            printed_seen += 1
            continue
        drawn.append(request)
        assert request.drawn_after == printed_seen
        assert request.command == ts.CMD_AUTH and request.touch
        assert request.expected == "ERR_REPLAY" and request.fault == ""
        frame = request.frame()
        assert frame[62] == ts.crc8(frame[:62]) and frame[63] == 0x7E
        assert any(r.nonce == request.nonce and r.challenge == request.challenge for r in ring)
        assert request.source in {r.label for r in ring}
        if request.twin:
            assert following_printed
            following = next(r for r in requests if r.drawn_after is None
                             and r.label == [row[0] for row in (ts2.ROWS if following_printed == 2 else ts.ROWS)][printed_seen])
            assert request.nonce == following.nonce
            assert request.challenge != following.challenge
        else:
            assert request.challenge == next(r.challenge for r in ring if r.label == request.source)
    assert len(drawn) == ts.DRAWN_REPLAYS


def test_level2_guard_1000_seeds():
    """Every drawn replay is a pair in a ring this test keeps; eight; corners; twin places."""
    combos = Counter()
    places = set()
    adjacent = False
    for seed in range(1000):
        requests = ts2.build(seed)
        printed = [r for r in requests if r.drawn_after is None]
        assert [r.label for r in printed] == list(ts2.LABELS)
        assert len(printed) == 31 and len(requests) == 39
        _check_sequences(requests)
        _check_drawn_in_ring(requests, 2)
        drawn = [r for r in requests if r.drawn_after is not None]
        gaps = [r.drawn_after for r in drawn]
        assert len(gaps) == 8
        assert all(gap >= 2 for gap in gaps)
        assert any(gap < 7 for gap in gaps)
        assert sum(16 < gap < 24 for gap in gaps) >= 2
        assert any(gap > 28 for gap in gaps)
        assert max(Counter(gaps).values()) <= 2
        twin_draws = [r for r in drawn if r.drawn_after in ts2.TWIN_GAPS]
        assert all(r.twin for r in twin_draws)
        assert all(r.drawn_after not in ts2.TWIN_GAPS for r in drawn if not r.twin)
        combos[ts2.twin_counts(requests)] += 1
        places.add(tuple(sorted(gaps)))
        adjacent = adjacent or any(
            a.drawn_after is not None and b.drawn_after == a.drawn_after
            for a, b in zip(requests, requests[1:]))
    assert len(places) > 1 and adjacent
    feasible = {(a, b, c) for a in range(3) for b in range(3) for c in range(3)
                if (a, b, c) != (0, 0, 0) and a + b + c <= 4}
    assert set(combos) == feasible
    assert max(combos.values()) <= 80        # at most 8 % of 1000 draws


def test_level3_guard_1000_seeds():
    """Same eight drawn replays in the ring; 2/3/3 per power-up; after each cut before the next accepted."""
    combos = Counter()
    for seed in range(1000):
        requests = ts.build(seed)
        printed = [r for r in requests if r.drawn_after is None]
        assert [r.label for r in printed] == list(ts.LABELS)
        assert len(printed) == 28 and len(requests) == 36
        assert [r.label for r in printed if r.cut_after] == ["AUTH_103", "AUTH_109"]
        _check_sequences(requests)
        _check_drawn_in_ring(requests, 3)
        cut_rows = [i for i, r in enumerate(requests) if r.cut_after]
        before = [r for r in requests[:cut_rows[0] + 1] if r.drawn_after is not None]
        middle = [r for r in requests[cut_rows[0] + 1:cut_rows[1] + 1] if r.drawn_after is not None]
        after = [r for r in requests[cut_rows[1] + 1:] if r.drawn_after is not None]
        assert (len(before), len(middle), len(after)) == (2, 3, 3)
        # After each cut at least one drawn stands before the first printed request accepted
        # there, with a pair accepted before that cut.
        printed_numbers = {r.label: n for n, r in enumerate(printed, 1)}
        for cut_row in cut_rows:
            first_ok = next(i for i in range(cut_row + 1, len(requests))
                            if requests[i].drawn_after is None and requests[i].expected == "OK")
            chosen = [r for r in requests[cut_row + 1:first_ok] if r.drawn_after is not None]
            cut_label = requests[cut_row].label
            assert any(printed_numbers[r.source] <= printed_numbers[cut_label]
                       for r in chosen), (seed, cut_row)
        twin_draws = [r for r in requests if r.drawn_after in ts.TWIN_GAPS]
        assert all(r.twin for r in twin_draws)
        assert all(r.drawn_after not in ts.TWIN_GAPS for r in requests
                   if r.drawn_after is not None and not r.twin)
        combos[ts.twin_counts(requests)] += 1
    feasible = {(a, b, c) for a in range(3) for b in range(3) for c in range(3)
                if (a, b, c) != (0, 0, 0) and a + b <= 2}
    assert set(combos) == feasible
    assert max(combos.values()) <= 80


def test_the_most_frequent_twin_combination_is_at_most_8_percent():
    """Point 8: a program that guesses the twin combination passes at most 8 % of draws."""
    for module in (ts2, ts):
        counts = Counter(module.twin_counts(module.build(seed)) for seed in range(1, 1001))
        assert max(counts.values()) <= 80, (module.__name__, max(counts.values()))


def test_level4_guard_1000_seeds_with_a_ring_kept_by_the_test():
    """Point 5: every expected answer is the statement's rules, with a ring written here."""
    for seed in range(1000):
        rows = ts4.build(seed)
        assert len(rows) == 167
        assert sum(r.kind == "replay" for r in rows) == 49
        assert sum(r.kind != "replay" for r in rows) == 118
        assert sum(len(r.cuts) for r in rows) == 13
        plan = ts4.cut_plan(__import__("random").Random(f"yubikey4-{seed}"))
        ring: list[tuple[int, bytes]] = []
        reused = []
        reused_rows = []
        auth_number = 0
        for number, row in enumerate(rows, 1):
            request = row.request
            pair = (request.nonce, request.challenge)
            if row.kind == "replay":
                assert pair in ring, (seed, number, row.of)
                assert request.expected == "ERR_REPLAY"
                assert row.request.label.startswith("REPLAY_OF_")
                continue
            auth_number += 1
            full = len(ring) == ts.RING_SIZE
            expected = ("ERR_REPLAY" if pair in ring or
                        (full and request.nonce < min(n for n, _ in ring)) else "OK")
            assert request.expected == expected, (seed, number, row.kind)
            if row.kind == "low":
                assert request.label == "LOW_NONCE_SEVEN_PAIRS"
                assert len(ring) == 7 and request.nonce < min(n for n, _ in ring)
            if request.label.startswith("REUSED_NONCE_"):
                n = int(request.label.split("_")[-1])
                reused.append(n)
                reused_rows.append((number, request.nonce))
                assert auth_number == n
                assert request.nonce in {n for n, _ in ring}
                assert all(challenge != request.challenge for nonce, challenge in ring
                           if nonce == request.nonce)
                assert n not in plan and n != 8 and n <= 118 - 8
            if request.label.startswith(("AUTH_", "REUSED_NONCE_")):
                pass
            ring = (ring + [pair])[-ts.RING_SIZE:]
        assert len(reused) == 8 and len(set(reused)) == 8
        assert min(reused) <= 10
        assert sum(12 <= n <= 39 for n in reused) >= 2
        assert sum(41 <= n <= 74 for n in reused) >= 2
        assert sum(n >= 76 for n in reused) >= 2
        # Replay places are drawn numbers from 41 to 110, 35 distinct ones.
        replays = [n for n, row in enumerate(rows, 1) if row.kind == "replay"
                   and 41 <= n <= 110 and not row.of == 0]
        # The early and trailing replays are 6 and 8; the rest are the drawn places.
        drawn_places = [n for n, row in enumerate(rows, 1) if row.kind == "replay"]
        assert len(drawn_places) == 49
        # At least three of the eight cases have a next replay with the same nonce before
        # the pair leaves the ring.
        good = 0
        for start, nonce in reused_rows:
            further = 0
            for m in range(start + 1, len(rows) + 1):
                row = rows[m - 1]
                if row.kind == "replay":
                    if row.request.nonce == nonce:
                        good += 1
                        break
                    break
                further += 1
                if further >= ts.RING_SIZE:
                    break
        assert good >= 3, (seed, good, reused)


def _failures(tree: str, seeds: range, level: int) -> dict[int, set[str]]:
    with tempfile.TemporaryDirectory(prefix="yk-draws2-") as tmp:
        work = Path(tmp)
        subprocess.run([str(MUTATIONS / "apply.sh"), tree, str(work / "tree")], check=True)
        if level == 2:
            exe = twin.build(work / "tree/reference/firmware-l2", work / "build", arm=True)

            def one(seed):
                requests = ts2.build(seed)
                with tempfile.TemporaryDirectory(dir=tmp) as folder:
                    log = twin.session(exe, requests, Path(folder), power_ups=1)["renode_log"]
                    verdicts = judge.level2_verdicts(requests, judge.host_events(log))
                return seed, {v.name.lower() for v in verdicts if not v.passed}
        elif level == 3:
            exe = twin.build(work / "tree/reference/firmware", work / "build", arm=True)

            def one(seed):
                requests = ts.build(seed)
                with tempfile.TemporaryDirectory(dir=tmp) as folder:
                    evidence = twin.session(exe, requests, Path(folder))
                    verdicts = judge.judge(requests, **evidence)
                return seed, {v.name.lower() for v in verdicts if not v.passed}
        else:
            exe = twin.build(work / "tree/reference/firmware-l4", work / "build", arm=True,
                             host="twin_nor.c")

            def one(seed):
                rows = ts4.build(seed)
                with tempfile.TemporaryDirectory(dir=tmp) as folder:
                    log = twin.session4(exe, rows, Path(folder))
                    verdicts = judge4.judge(rows, log)
                return seed, {v.name.lower() for v in verdicts if not v.passed}
        with ThreadPoolExecutor(4) as pool:
            return dict(pool.map(one, seeds))


@pytest.mark.parametrize("tree, level", [
    ("l2_plays_the_table", 2), ("l2_plays_by_nonce", 2), ("l2_plays_by_seq", 2),
    ("plays_the_table", 3), ("plays_by_nonce", 3), ("plays_by_seq", 3),
    ("l4_plays_the_table", 4), ("l4_plays_by_place", 4),
])
def test_every_red_team_row_fails_all_200_draws(tree, level):
    found = _failures(tree, range(1, 201), level)
    passes = [seed for seed, failed in found.items() if not failed]
    assert not passes, (tree, len(passes), passes[:5])


def test_plays_the_table_of_levels_3_and_4_fails_on_the_twin(tmp_path):
    assert "drawn_replays" in _failures("plays_the_table", range(1, 2), 3)[1]
    assert _failures("l4_plays_the_table", range(1, 2), 4)[1]


@pytest.mark.parametrize("tree", draws.TREES)
def test_a_red_team_tree_fails_at_the_fixed_seeds(tree):
    assert min(draws.failures(twin.ROOT / tree, range(1, 3))) >= 6


def test_refused_replays_write_no_flash():
    """Point 4: the flash checks read nothing that drawn replays change."""
    requests = ts.build(1)
    stripped = [r for r in requests if r.drawn_after is None]
    with tempfile.TemporaryDirectory(prefix="yk-flash-") as tmp:
        work = Path(tmp)
        exe = twin.build(ROOT / "reference/firmware", work / "build", arm=True)
        full = twin.session(exe, requests, work / "full")
        plain = twin.session(exe, stripped, work / "plain")
    assert full["control_log"] == plain["control_log"]
    assert full["console"] == plain["console"]
