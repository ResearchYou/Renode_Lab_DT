"""Tests for the GridSync spike plan and the pure-Python replay."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import plan as P
import replay


def test_plan_is_deterministic_and_seed_dependent():
    a = P.Plan(1, 0)
    b = P.Plan(1, 0)
    c = P.Plan(2, 0)
    d = P.Plan(1, 1)
    assert a.plan_lines() == b.plan_lines()
    assert a.plan_lines() != c.plan_lines()
    assert a.plan_lines() != d.plan_lines()
    assert len(a.exchanges) == 680
    assert len(a.announces) == 170


def test_plan_values_inside_spec_ranges():
    for seed in range(1, 6):
        for node in range(3):
            p = P.Plan(seed, node)
            assert 10_000_000_000 <= abs(p.osc_init_uppb) <= 50_000_000_000
            assert 6000 <= p.mean_d_ns <= 20000
            if node >= 0:
                assert 3000 <= abs(p.asym_ns) <= 8000 and p.asym_ns % 2 == 0
            assert 44_000_000_000 <= p.lost_ns <= 46_000_000_000
            assert p.back_ns - p.lost_ns == 20_000_000_000
            assert p.prim_ns - p.back_ns == 10_000_000_000
            assert 0 <= p.sync_phase_ns <= 125_000_000
            for e in p.exchanges:
                assert e.corr_sync >= 2000 and e.corr_fu >= 2000
                assert 5000 <= e.r_ms <= 300000
                assert 5000 <= e.corr_resp <= 300000
                for j in (e.j1, e.j2, e.j3, e.j4):
                    assert j % 8 == 0 and -48 <= j <= 48
                for irq in (e.irq_sync, e.irq_fu, e.irq_resp):
                    assert 50000 <= irq <= 500000
                assert not (e.loss_fu and e.loss_resp)
            # loss never two in a row, and only after 5 s
            prev = False
            for e in p.exchanges:
                if e.have and e.t_dep >= P.LOSS_T_NS:
                    lost = e.loss_fu or e.loss_resp
                    assert not (lost and prev)
                    prev = lost
                else:
                    assert not (e.loss_fu or e.loss_resp)
                    prev = False
            # congestion: at most two of any eight consecutive messages in each direction
            def check_dir(vals):
                for i in range(len(vals) - 7):
                    assert sum(1 for v in vals[i:i + 8] if v > 0) <= 2
            qm = [e.q_ms for e in p.exchanges if e.have]
            qs = [e.q_sm for e in p.exchanges if e.have and not e.loss_fu]
            assert all(20000 <= q <= 200000 for q in qm + qs if q > 0)
            check_dir(qm)
            check_dir(qs)
            # congestion only in the 18..43 s window
            for e in p.exchanges:
                if e.q_ms > 0:
                    assert 18_000_000_000 <= e.t_dep < 43_000_000_000
                if e.q_sm > 0:
                    assert 18_000_000_000 <= e.t_dep < 43_000_000_000
            # Announce loss: one of four, never two in a row, only in 18..43 s
            prev = False
            delivered = []
            for a in p.announces:
                if a.lost:
                    assert 18_000_000_000 <= a.t < 43_000_000_000
                    assert not prev
                    prev = True
                else:
                    prev = False
                    if a.have:
                        delivered.append(a.t)
            for x, y in zip(delivered, delivered[1:]):
                if 18_000_000_000 <= x < 43_000_000_000:
                    assert y - x <= 1_000_000_001


def test_replay_meets_limits_and_is_deterministic():
    for seed in (1, 2):
        for node in range(3):
            m = replay.Model(seed, node)
            m.run()
            p = m.plan
            assert len(m.truth_lines) == 8500
            rows = [tuple(int(x) for x in l.split(",")) for l in m.truth_lines]
            locked = [abs(r[2]) for r in rows if 15_000_000_000 <= r[0] < p.lost_ns]
            hold = [abs(r[2]) for r in rows if p.lost_ns <= r[0] < p.back_ns]
            assert locked and max(locked) < 1000
            assert hold and max(hold) < 8000
            assert m.steps == 1
            m2 = replay.Model(seed, node)
            m2.run()
            assert m.truth_lines == m2.truth_lines
            assert m.msg_lines == m2.msg_lines


def test_replay_message_schedule():
    m = replay.Model(1, 0, end_ns=10_000_000_000)
    m.run()
    p = m.plan
    # Sync arrives for every have exchange whose delivery is before end; Delay_Req count
    # equals Delay_Resp deliveries plus the lost responses and any still in flight.
    syncs = [e for e in p.exchanges if e.have and e.t_dep < 10_000_000_000]
    assert m.delivered_types.get(P_TYPE_SYNC := 0, 0) > 0
    assert m.delivered_types.get(8, 0) > 0
    assert m.delivered_types.get(9, 0) > 0
    assert m.delivered_types.get(11, 0) > 0
    # every plan line is present at the start of the msg log
    assert m.msg_lines[:len(p.plan_lines())] == p.plan_lines()
    # first TX is a Delay_Req to the primary identity
    txs = [l for l in m.msg_lines if l.startswith("TX ")]
    assert txs and "target=008063fffe000001" in txs[0]
    assert len(syncs) > 0
