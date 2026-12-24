from __future__ import annotations

import token_script as ts

SEEDS = range(300)


def statuses(requests: list[ts.Request]) -> list[str]:
    """The rules of problem.md, written down once more, independent of the ROWS table."""
    ring: list[tuple[int, bytes]] = []
    out = []
    for r in requests:
        frame = r.frame()
        if frame[62] != ts.crc8(frame[:62]) or frame[63] != 0x7E:
            out.append("ERR_CRC")
        elif r.command == ts.CMD_GET_INFO:
            out.append("OK")
        elif r.command != ts.CMD_AUTH:
            out.append("ERR_CMD")
        elif not r.touch:
            out.append("ERR_TOUCH")
        elif (r.nonce, r.challenge) in ring or (
                len(ring) == ts.RING_SIZE and r.nonce < min(n for n, _ in ring)):
            out.append("ERR_REPLAY")
        else:
            ring = (ring + [(r.nonce, r.challenge)])[-ts.RING_SIZE:]
            out.append("OK")
    return out


def test_the_expected_answers_follow_from_the_rules_for_every_draw():
    for seed in SEEDS:
        requests = ts.build(seed)
        assert statuses(requests) == [r.expected for r in requests], seed


def test_a_seed_repeats_and_two_seeds_differ():
    assert ts.build(5) == ts.build(5)
    assert ts.build(5)[1].challenge != ts.build(6)[1].challenge
    assert ts.build(5)[1].nonce != ts.build(6)[1].nonce


def test_sequence_numbers_repeat_only_where_the_script_says():
    for seed in SEEDS:
        requests = {r.label: r for r in ts.build(seed)}
        assert requests["REPLAY_SAME_SEQ"].seq == requests["AUTH_102"].seq
        assert len({r.seq for r in requests.values()}) == len(requests) - 1


def test_the_cuts_and_the_ring_at_each_cut():
    requests = ts.build(1)
    assert ts.cut_rows(requests) == [6, 20]
    assert len(ts.ring_after(requests, 6)) == 4
    assert [r.label for r in ts.ring_after(requests, 20)] == [
        "NONCE_NEW_CHALLENGE", "NONCE_LAST_BYTE", "AUTH_104", "AUTH_105", "AUTH_106", "AUTH_107",
        "AUTH_108", "AUTH_109"]
