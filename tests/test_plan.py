"""The plan of one seed against the stimulus table of SPEC section 4."""
import collections
import json
import subprocess
import sys

import pytest
from conftest import ROOT

from trusted.model import cg_plan as p

SEEDS = (1, 2, 3, 17, 4242)

# one entry per row of the table of SPEC section 4: (first level, start ms, end ms, {event: count})
ROWS = {
    "boot_connect": (1, 0, 1000, {}),
    "mixed_split_pulse": (1, 0, 8000, {"mixed": 26, "split": 6, "door_pulse": 1}),
    "subset_reads": (1, 1000, 8000, {"subset": 6}),
    "twin_window": (1, 8000, 10000, {"twin": 8}),
    "exceptions": (1, 10000, 14000, {"exc01": 2, "exc02": 2}),
    "silent_absent_slow": (1, 14000, 22000, {"silent": 3, "absent": 2, "slow": 3}),
    "broken_replies": (1, 22000, 28000, {"bad_crc": 2, "truncated": 2, "wrong_addr": 2, "wrong_func": 2}),
    "back_to_back": (1, 28000, 32000, {"b2b": 80}),
    "late_replies": (2, 32000, 36000, {"late": 2, "late_repeat": 2}),
    "stalls": (2, 36000, 42000, {"stall": 3}),
    "pipelines": (2, 42000, 47000, {"pipe4": 2, "pipe8": 1, "pipe_other": 3}),
    "broadcast_reserved": (2, 47000, 50000, {"broadcast": 2, "bcast_follow": 2, "reserved": 2}),
    "reconnects": (2, 50000, 58000, {"reconn_half": 4, "reconn_bus": 2, "reconn_clean": 2}),
    "bad_requests": (2, 58000, 60000, {"proto_id": 2, "len300": 1, "len1": 1}),
}


def ops_of(plan, *events):
    return [(c, op) for c in p.CLIENTS for op in plan.ops[c] if op.event in events]


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("row", ROWS)
def test_row(row, level):
    first, start, end, events = ROWS[row]
    for seed in SEEDS:
        plan = p.draw(seed, level)
        counts = plan.counts()
        if row == "boot_connect":
            connects = {c: op.t_ms for c in p.CLIENTS for op in plan.ops[c] if op.op == p.OP_CONNECT}
            assert 200 <= connects["panel"] - connects["scada"] <= 600 and connects["panel"] < end
            continue
        if level < first:
            assert not ops_of(plan, *events), "a level 2 row in a level 1 plan"
            continue
        assert {e: counts[e] for e in events} == events
        assert all(start <= op.t_ms < end for _, op in ops_of(plan, *events))


@pytest.mark.parametrize("level", (1, 2))
def test_same_seed_same_plan_two_seeds_differ(level):
    a, b = p.draw(1, level).to_dict(), p.draw(1, level).to_dict()
    assert a == b
    assert p.draw(2, level).to_dict() != a


def test_level_1_is_the_start_of_level_2():
    one, two = p.draw(5, 1), p.draw(5, 2)
    for c in p.CLIENTS:
        assert one.ops[c] == two.ops[c][:len(one.ops[c])]
    assert one.end_ms == 32000 and two.end_ms == 60000


def test_command_line_prints_the_plan():
    out = subprocess.run([sys.executable, "-m", "trusted.model.cg_plan", "--seed", "3", "--level", "2", "--json"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == json.loads(json.dumps(p.draw(3, 2).to_dict()))


@pytest.mark.parametrize("seed", range(1, 21))
def test_devices_can_tell_requests_apart(seed):
    """A device recognises a request by unit and PDU; only the repeat after a late reply is equal."""
    plan = p.draw(seed, 2)
    keys = collections.Counter(p.page_key(r.unit, bytes.fromhex(r.pdu)) for r in plan.rules)
    assert sum(n - 1 for n in keys.values()) == 2
    numbers = [a.n for _, _, a in plan.requests()]
    assert len(numbers) == len(set(numbers))
    for c in p.CLIENTS:
        tids = [a.tid for cc, _, a in plan.requests() if cc == c]
        assert len(tids) == len(set(tids))


def test_drawn_identities():
    for seed in SEEDS:
        plan = p.draw(seed, 2)
        ids = {plan.unit_a, plan.unit_b, *plan.absent}
        assert len(ids) == 4 and all(2 <= i <= 247 for i in ids)
        assert not set(plan.unknown_fcs) & {1, 2, 3, 4, 5, 6, 15, 16}
        assert all(0 <= o <= 100 for o in plan.start_offset_ms.values())
        assert all(5 <= r.delay_ms <= 150 for r in plan.rules if r.action == p.ACT_NORMAL and r.unit)


def test_split_requests():
    for seed in range(1, 41):
        for c in p.CLIENTS:
            assert any(op.cuts[0] < 7 for cc, op in ops_of(p.draw(seed, 1), "split") if cc == c), "in the header"
        for _, op in ops_of(p.draw(seed, 1), "split"):
            c0, c1 = op.cuts
            assert 0 < c0 < len(op.data) // 2 and (c1 == 0 or c0 < c1 < len(op.data) // 2)
            assert 5 <= op.pause_ms <= 50


def test_twin_window():
    plan = p.draw(1, 1)
    scada, panel = ([op for op in plan.ops[c] if op.event == "twin"] for c in p.CLIENTS)
    for a, b in zip(scada, panel):
        x, y = a.adus[0], b.adus[0]
        assert a.t_ms == b.t_ms and x.tid == y.tid and x.unit != y.unit
        assert x.pdu[:2] == y.pdu[:2] and x.pdu[6:] == y.pdu[6:] and x.pdu[2:6] != y.pdu[2:6]


def test_broken_replies_one_of_each_kind_on_each_client():
    plan = p.draw(1, 1)
    rule = {r.n: r for r in plan.rules}
    for c in p.CLIENTS:
        actions = [rule[op.adus[0].n].action for op in plan.ops[c]
                   if op.event in ("bad_crc", "truncated", "wrong_addr", "wrong_func")]
        assert sorted(actions) == [p.ACT_BAD_CRC, p.ACT_TRUNCATED, p.ACT_WRONG_ADDR, p.ACT_WRONG_FUNC]


def test_late_reply_is_followed_by_the_same_request():
    plan = p.draw(1, 2)
    rule = {r.n: r for r in plan.rules}
    late = ops_of(plan, "late")
    for (c, op), (c2, again) in zip(late, ops_of(plan, "late_repeat")):
        assert c == c2 and op.adus[0].pdu == again.adus[0].pdu and op.adus[0].tid != again.adus[0].tid
        assert rule[op.adus[0].n].action == p.ACT_LATE and rule[op.adus[0].n].delay_ms == 600
        assert again.t_ms - op.t_ms >= 1000
        assert not [o for cc in p.CLIENTS for o in plan.ops[cc] if op.t_ms < o.t_ms < again.t_ms]


def test_stalls():
    for seed in SEEDS:
        plan = p.draw(seed, 2)
        stalls = ops_of(plan, "stall")
        assert all(1000 <= op.pause_ms <= 3000 and 3 <= op.cuts[0] <= 9 for _, op in stalls)
        assert any(op.cuts[0] <= 6 for _, op in stalls) and any(op.cuts[0] >= 8 for _, op in stalls)
        for c, op in stalls:
            other = [o for o in plan.ops["panel" if c == "scada" else "scada"]
                     if op.t_ms < o.t_ms < op.t_ms + op.pause_ms]
            assert len(other) >= 3, "the other client polls through the stall"


def test_pipelines():
    for seed in SEEDS:
        plan = p.draw(seed, 2)
        pipes = ops_of(plan, "pipe4", "pipe8")
        assert sorted(len(op.adus) for _, op in pipes) == [4, 4, 8]
        assert all(len(op.data) // 2 <= 1460 and op.nresp == len(op.adus) for _, op in pipes)


def test_each_broadcast_is_followed_by_the_other_client():
    plan = p.draw(1, 2)
    for (c, op), (c2, follow) in zip(sorted(ops_of(plan, "broadcast"), key=lambda x: x[1].t_ms),
                                     sorted(ops_of(plan, "bcast_follow"), key=lambda x: x[1].t_ms)):
        assert c != c2 and op.adus[0].unit == 0 and op.nresp == 0 and 0 <= follow.t_ms - op.t_ms <= 5
    assert all(248 <= a.unit <= 255 for _, o in ops_of(plan, "reserved") for a in o.adus)


def test_reconnects_are_the_panels():
    plan = p.draw(1, 2)
    aborts = [op for op in plan.ops["panel"] if op.op == p.OP_ABORT]
    assert len(aborts) == 8 and not [op for op in plan.ops["scada"] if op.op == p.OP_ABORT]
    for op in aborts:
        size = len(op.data) // 2
        if op.event == "reconn_half":
            assert 3 <= size < 6 + int(op.data[8:12], 16) if size >= 6 else size >= 3
        else:
            assert (size == 0) == (op.event == "reconn_clean")


def test_values_that_must_differ_are_registers():
    for seed in range(1, 41):
        plan = p.draw(seed, 2)
        for _, op in ops_of(plan, "twin", "late", "late_repeat"):
            assert op.adus[0].pdu[:2] in ("03", "04")


def test_the_door_pulse_and_the_broadcasts_move_coils():
    for seed in range(1, 41):
        plan = p.draw(seed, 2)
        on = bytes.fromhex(ops_of(plan, "door_pulse")[0][1].adus[0].pdu)
        assert not p.data_word(seed, plan.unit_a, int.from_bytes(on[1:3], "big"), 0) & 1
        follows = [op.adus[0].pdu for _, op in ops_of(plan, "bcast_follow")]
        for _, op in ops_of(plan, "broadcast"):
            pdu = op.adus[0].pdu
            assert pdu[:2] == "0f" and "01" + pdu[2:10] in follows


def test_pipelines_have_drawn_lengths():
    for seed in SEEDS:
        for _, op in ops_of(p.draw(seed, 2), "pipe4", "pipe8"):
            assert sum(a.pdu[:2] in ("0f", "10") for a in op.adus) == len(op.adus) // 2


def test_replies_cut_in_a_third():
    plan = p.draw(1, 2)
    normal = [r for r in plan.rules if r.action == p.ACT_NORMAL and r.unit]
    cut = [r for r in normal if r.cuts[0]]
    assert len(cut) == round(len(normal) / 3)
    for r in cut:
        size = p.reply_len(bytes.fromhex(r.pdu), plan, r.unit)
        assert 0 < r.cuts[0] < size and (not r.cuts[1] or r.cuts[0] < r.cuts[1] < size)


def test_subset_reads_are_nested_and_new():
    for seed in (1, 2, 3, 4, 5):
        plan = p.draw(seed, 1)
        assert plan.counts()["subset"] == 6
        subs = ops_of(plan, "subset")
        assert len(subs) == 6
        # pair the two requests of each subset event by near times
        subs_sorted = sorted(((c, op) for c, op in subs), key=lambda x: x[1].t_ms)
        seen_pairs = []
        used = set()
        for i, (c1, o1) in enumerate(subs_sorted):
            if (c1, o1.t_ms) in used:
                continue
            partner = None
            for c2, o2 in subs_sorted[i + 1:]:
                if (c2, o2.t_ms) in used or c2 == c1:
                    continue
                if 80 <= o2.t_ms - o1.t_ms <= 300:
                    partner = (c2, o2)
                    break
            assert partner is not None
            used.add((c1, o1.t_ms)); used.add((partner[0], partner[1].t_ms))
            seen_pairs.append((o1, partner[1]))
        assert len(seen_pairs) == 3
        for o1, o2 in seen_pairs:
            d1, d2 = o1.adus[0], o2.adus[0]
            p1, p2 = bytes.fromhex(d1.pdu), bytes.fromhex(d2.pdu)
            assert d1.unit == d2.unit and p1[0] == p2[0] and p1[0] in (3, 4)
            q = int.from_bytes(p1[3:5], "big"); q2 = int.from_bytes(p2[3:5], "big")
            lo = int.from_bytes(p1[1:3], "big"); hi = int.from_bytes(p2[1:3], "big")
            assert 8 <= q <= 40 and 1 <= q2 <= q - 1 and lo <= hi and hi + q2 <= lo + q
            # both PDUs are new for the unit
            rules = [r for r in plan.rules if r.unit == d1.unit and r.pdu in (d1.pdu, d2.pdu)]
            assert len(rules) == 2
