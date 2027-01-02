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
    assert all(r.drawn_after is not None and not r.group for r in repeats)
    assert all(not r.repeats_seq for r in requests if r.group)
    for number, request in enumerate(requests):
        if request.fault == "same_seq":
            assert request.label == "REPLAY_SAME_SEQ"
            assert request.seq == by_label["AUTH_102"].seq
        elif request.repeats_seq:
            assert request.drawn_after is not None
            assert request.seq == by_label[request.source].seq
        else:
            assert request.seq == (first + number) & 0xFF, request.label


def test_sequence_numbers_guard_1000_seeds():
    """Guard c: sequence numbers count up; the two old ones are other-four drawn replays."""
    for module in (ts2, ts):
        for seed in range(1000):
            _check_sequences(module.build(seed))


LEVEL_SPECS = {
    2: {
        "module": ts2,
        "printed": 31,
        "requests": 39,
        "groups": {"A": ((12, 13), (11, 12, 13), 6),
                   "B": ((25,), (24, 25), 3)},
        "group_gaps": (11, 12, 13, 24, 25),
        "other": (tuple(range(2, 7)), tuple(range(17, 24)), (29, 30)),
    },
    3: {
        "module": ts,
        "printed": 28,
        "requests": 36,
        "groups": {"A": ((13, 14), (12, 13, 14), 6),
                   "B": ((22,), (21, 22), 3)},
        "group_gaps": (12, 13, 14, 21, 22),
        "other": (tuple(range(2, 6)), None, (6, 20)),
    },
}


def _ring_sources(requests: list[ts.Request], level: int):
    """Walk the script keeping the ring the test itself keeps, checking every drawn replay."""
    spec = LEVEL_SPECS[level]
    printed_labels = list(spec["module"].LABELS)
    printed = [r for r in requests if r.drawn_after is None]
    assert [r.label for r in printed] == printed_labels
    assert len(printed) == spec["printed"] and len(requests) == spec["requests"]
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
        assert request.challenge == next(r.challenge for r in ring if r.label == request.source)
        if not request.group:
            following = printed[request.drawn_after]
            nonces = {r.nonce for r in ring}
            if following.nonce in nonces and len(nonces - {following.nonce}) > 0:
                assert request.nonce != following.nonce, (level, request.drawn_after)
            assert request.drawn_after not in spec["group_gaps"]
    assert len(drawn) == ts.DRAWN_REPLAYS
    return printed, drawn


def test_twin_groups_guard_1000_seeds():
    """Guard a: each group has its printed rows in order and two drawn replays in the test's
    ring, all C(4,2)=6 and C(3,1)=3 arrangements occur near their share; the other four
    keep their places and nonces."""
    for level, spec in LEVEL_SPECS.items():
        module = spec["module"]
        arrangements = {name: Counter() for name in spec["groups"]}
        other_gap_counts = Counter()
        for seed in range(1000):
            requests = module.build(seed)
            printed, drawn = _ring_sources(requests, level)
            assert len([r for r in drawn if r.group]) == 4
            assert len([r for r in drawn if not r.group]) == 4
            for name, (printed_numbers, gaps, choices) in spec["groups"].items():
                labels = [printed[number - 1].label for number in printed_numbers]
                printed_group = [r for r in requests if r.label in labels]
                assert [r.label for r in printed_group] == labels
                group_drawn = [r for r in drawn if r.group == name]
                assert len(group_drawn) == 2
                members = [r for r in requests if r.group == name or r.label in labels]
                positions = [i for i, r in enumerate(requests)
                             if r.group == name or r.label in labels]
                assert positions == list(range(min(positions), max(positions) + 1))
                assert len(members) == len(printed_numbers) + 2
                assert len({r.nonce for r in members}) == 1
                counts = Counter(r.drawn_after for r in group_drawn)
                arrangement = tuple(counts[gap] for gap in gaps)
                assert sum(arrangement) == 2
                assert all(0 <= n <= 2 for n in arrangement)
                arrangements[name][arrangement] += 1
            others = [r for r in drawn if not r.group]
            gaps = Counter(r.drawn_after for r in others)
            other_gap_counts.update(gaps)
            assert max(gaps.values()) <= 2
            if level == 2:
                assert sum(gaps[g] for g in spec["other"][0]) == 1
                assert sum(gaps[g] for g in spec["other"][1]) == 2
                assert sum(gaps[g] for g in spec["other"][2]) == 1
                assert set(gaps) <= set(spec["other"][0]) | set(spec["other"][1]) | set(spec["other"][2])
            else:
                assert sum(gaps[g] for g in spec["other"][0]) == 2
                assert gaps[6] == 1 and gaps[20] == 1
                assert set(gaps) <= set(spec["other"][0]) | {6, 20}
        for name, (_, gaps, choices) in spec["groups"].items():
            assert set(arrangements[name]) == set(_compositions(2, len(gaps)))
            for arrangement, count in arrangements[name].items():
                expected = 1.0 / choices
                assert abs(count / 1000 - expected) <= 0.045, (level, name, arrangement, count)


def _compositions(total: int, parts: int) -> list[tuple[int, ...]]:
    if parts == 1:
        return [(total,)]
    return [(first, *rest)
            for first in range(total + 1)
            for rest in _compositions(total - first, parts - 1)]


def _blind_program_passes(requests: list[ts.Request], level: int) -> bool:
    """The best program that sees no challenge: knows the table, the numbers and the sequence
    numbers. A drawn replay with an old sequence number is seen through and refused. A group
    is guessed with a fixed arrangement: the last printed count requests are taken as the
    printed ones. It passes when every group arrangement is that one."""
    spec = LEVEL_SPECS[level]
    first = requests[0].seq
    for name, (printed_numbers, gaps, _) in spec["groups"].items():
        labels = {spec["module"].LABELS[number - 1] for number in printed_numbers}
        members = [r for r in requests if r.group == name or r.label in labels]
        unrevealed = []
        for request in members:
            index = requests.index(request)
            old_seq = (request.drawn_after is not None and
                       request.seq != (first + index) & 0xFF)
            if old_seq:
                assert request.drawn_after is not None
            else:
                unrevealed.append(request)
        p = len(printed_numbers)
        guess = unrevealed[-p:]
        actual = [r for r in members if r.drawn_after is None]
        if guess != actual:
            return False
    return True


def test_best_challenge_blind_program_passes_at_most_7_percent():
    """Guard b: the best challenge-blind program passes at most 7 % of 1,000 draws; the true
    value is 1/C(4,2) * 1/C(3,1) = 1/18 = 5.6 %."""
    for level, spec in LEVEL_SPECS.items():
        passes = sum(_blind_program_passes(spec["module"].build(seed), level)
                     for seed in range(1000))
        assert passes <= 70, (level, passes)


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
    if tree in ("l2_plays_by_nonce", "plays_by_nonce"):
        # The program bets the LAST printed_count requests of each group are the printed
        # ones, so it passes when both groups happen to match: near 1 of 18 draws.
        assert 4 <= len(passes) <= 22, (tree, len(passes), passes[:10])
        assert 1 not in passes and 2 not in passes, (tree, passes[:10])
    else:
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
