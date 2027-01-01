"""The drawn replays of level 2, and the red-team trees at the seeds and draws."""

from __future__ import annotations

import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import draws
import judge
import pytest
import token_script as ts
import token_script2 as ts2
import twin

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests" / "mutations"


@pytest.mark.parametrize("tree", draws.TREES)
def test_a_red_team_tree_fails_at_the_fixed_seeds(tree):
    assert min(draws.failures(twin.ROOT / tree, range(1, 3))) >= 9


def test_the_drawn_replays_follow_the_rules_for_1000_seeds():
    """Every drawn request is a pair in the ring at that moment; eight of them; the corners
    of the repair hold, and the places differ between seeds."""
    places = set()
    adjacent = False
    for seed in range(1000):
        requests = ts2.build(seed)
        printed = [r for r in requests if r.drawn_after is None]
        assert [r.label for r in printed] == list(ts2.LABELS)
        drawn = [r for r in requests if r.drawn_after is not None]
        assert len(drawn) == 8
        ring: list[tuple[int, bytes]] = []
        gaps = []
        printed_seen = 0
        previous_was_drawn = False
        for request in requests:
            if request.drawn_after is None:
                if request.is_auth and request.expected == "OK":
                    ring = (ring + [(request.nonce, request.challenge)])[-ts.RING_SIZE:]
                printed_seen += 1
                previous_was_drawn = False
                continue
            assert request.drawn_after == printed_seen
            assert request.command == ts.CMD_AUTH and request.touch
            assert request.expected == "ERR_REPLAY" and request.fault == ""
            frame = request.frame()
            assert frame[62] == ts.crc8(frame[:62]) and frame[63] == 0x7E
            assert (request.nonce, request.challenge) in ring
            gaps.append(request.drawn_after)
            adjacent = adjacent or previous_was_drawn
            previous_was_drawn = True
        assert len(gaps) == 8
        assert all(gap >= 2 for gap in gaps)                 # no place before the first accepted pair
        assert any(gap < 7 for gap in gaps)                  # at least one before request 7
        assert sum(16 < gap < 24 for gap in gaps) >= 2       # at least two between 16 and 24
        assert any(gap > 28 for gap in gaps)                 # at least one after 28
        assert max(Counter(gaps).values()) <= 2              # two may follow each other
        places.add(tuple(sorted(gaps)))
    assert len(places) > 1 and adjacent


def _failures(tree: str, seeds: range) -> dict[int, set[str]]:
    with tempfile.TemporaryDirectory(prefix="yk-draws2-") as tmp:
        work = Path(tmp)
        subprocess.run([str(MUTATIONS / "apply.sh"), tree, str(work / "tree")], check=True)
        exe = twin.build(work / "tree/reference/firmware-l2", work / "build", arm=True)
        out = {}
        for seed in seeds:
            requests = ts2.build(seed)
            with tempfile.TemporaryDirectory(dir=tmp) as folder:
                log = twin.session(exe, requests, Path(folder), power_ups=1)["renode_log"]
                verdicts = judge.level2_verdicts(requests, judge.host_events(log))
            out[seed] = {v.name.lower() for v in verdicts if not v.passed}
        return out


def test_l2_plays_the_table_fails_drawn_replays_at_seeds_1_to_3_and_200_draws():
    found = _failures("l2_plays_the_table", range(1, 201))
    assert all("drawn_replays" in failed for failed in found.values())
    for seed in (1, 2, 3):
        assert "drawn_replays" in found[seed]


def test_l2_plays_by_nonce_passes_162_of_200_draws_the_finding():
    """The nonce-distance table detects a drawn replay unless its distance equals the next
    printed row's distance expected OK (gaps before requests 12, 13 and 25). At seed 1 that
    happens and only drawn_replays and stale_boundary fail; at seeds 2 and 3 it passes."""
    found = _failures("l2_plays_by_nonce", range(1, 201))
    passes = [seed for seed, failed in found.items() if not failed]
    assert len(passes) == 162
    assert "drawn_replays" in found[1] and not found[2] and not found[3]


def test_plays_the_table_of_levels_3_and_4_passes_on_the_twin(tmp_path):
    from pathlib import Path as _Path
    work3, work4 = tmp_path / "l3", tmp_path / "l4"
    subprocess.run([str(MUTATIONS / "apply.sh"), "plays_the_table", str(work3)], check=True)
    subprocess.run([str(MUTATIONS / "apply.sh"), "l4_plays_the_table", str(work4)], check=True)
    assert twin.failed(twin.verdicts(work3 / "reference/firmware", 1, arm=True)) == []
    assert twin.failed(twin.verdicts4(work4 / "reference/firmware-l4", 1, arm=True)) == []
