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


def test_sequence_numbers_count_up_for_all_requests_but_the_named_exceptions():
    for seed in SEEDS:
        requests = ts.build(seed)
        first = requests[0].seq
        by_label = {r.label: r for r in requests if r.drawn_after is None}
        repeats = [r for r in requests if r.repeats_seq]
        assert len(repeats) == 2
        assert all(r.drawn_after is not None and not r.group for r in repeats)
        assert all(not r.repeats_seq for r in requests if r.group)
        for number, request in enumerate(requests):
            if request.fault == "same_seq":
                assert request.seq == by_label["AUTH_102"].seq
            elif request.repeats_seq:
                assert request.seq == by_label[request.source].seq
            else:
                assert request.seq == (first + number) & 0xFF


def test_the_cuts_and_the_ring_at_each_cut():
    requests = ts.build(1)
    cuts = ts.cut_rows(requests)
    assert [requests[n - 1].label for n in cuts] == ["AUTH_103", "AUTH_109"]
    assert len(ts.ring_after(requests, cuts[0])) == 4
    assert [r.label for r in ts.ring_after(requests, cuts[1])] == [
        "NONCE_NEW_CHALLENGE", "NONCE_LAST_BYTE", "AUTH_104", "AUTH_105", "AUTH_106", "AUTH_107",
        "AUTH_108", "AUTH_109"]
