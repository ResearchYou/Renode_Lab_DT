"""P's plan text against gate.draw."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402
import gate  # noqa: E402

CASES = [(level, seed) for level in (1, 2) for seed in (1, 2, 3)]


def lines_of(text, kind):
    return [w for w in (line.split() for line in text.splitlines()) if w[0] == kind]


@pytest.mark.parametrize("level,seed", CASES)
def test_sensors_and_connects_are_the_draw(level, seed):
    plan = gate.draw(level, seed)
    text = gen_plan.text(gen_plan.make(level, seed))
    assert gen_plan.header(text) == {"level": level, "seed": seed, "stall_us": 0,
                                     "t0_us": gen_plan.T0_US, "end_us": plan.end_us}
    sensors = [(int(w[1]), int(w[2]), int(w[3]), w[4], "" if w[5] == "-" else w[5],
                bytes.fromhex(w[6])) for w in lines_of(text, "S")]
    assert sensors == [(e.t, e.src, e.num, e.kind, e.reason, e.raw)
                       for e in plan.sensor_events if e.t < plan.end_us]
    connects = [(int(w[1]), w[3], int(w[4]), w[5]) for w in lines_of(text, "C")]
    assert sorted(connects) == sorted((c.connect_us, c.cid, c.port, c.role) for c in plan.conns)


@pytest.mark.parametrize("level,seed", CASES)
def test_client_bytes_and_actions_are_the_draw(level, seed):
    plan = gate.draw(level, seed)
    text = gen_plan.text(plan)
    for i, c in enumerate(plan.conns):
        sent = [(int(w[1]), w[3], bytes.fromhex(w[4])) for w in lines_of(text, "W")
                if int(w[2]) == i]
        parser = gate.StreamParser()
        frames = [f for _, _, raw in sent for f in parser.feed(raw)]
        masks = [body[0] for kind, body, _ in frames if kind == gate.TYPE_HELLO]
        assert masks == [mask for _, mask, _, _ in _hellos(c)]
        # the draw lists a persistent client's pings for 30 s; P's end at the run's end
        pings = [t for t in c.pings if t < plan.end_us
                 and (c.stop_frames_us is None or t <= c.stop_frames_us)]
        assert sum(kind == gate.TYPE_PING for kind, _, _ in frames) == len(pings)
        assert not parser.finish()
        for t, tag, raw in sent:
            if tag == "GLUED":
                assert len(raw) == gate.PING_FRAME + gate.HELLO_FRAME
        assert [int(w[1]) for w in lines_of(text, "X") if int(w[2]) == i] == \
            ([c.close_us] if c.close_us is not None else [])
        reads = [(int(w[1]), w[3]) for w in lines_of(text, "R") if int(w[2]) == i]
        assert reads == ([(c.stop_read_us, "0"), (c.resume_read_us, "1")] if c.role == "slow" else [])


def _hellos(c):
    """The draw's HELLOs, the one of a glued time once."""
    seen = {}
    for h in c.hellos:
        seen[h[0]] = h
    return [seen[t] for t in sorted(seen)]


def test_stall_override_changes_the_stall_alone():
    drawn, long = gate.draw(2, 1), gen_plan.make(2, 1, 12_000_000)
    slow = next(c for c in long.conns if c.role == "slow")
    assert (slow.stop_read_us, slow.resume_read_us, long.end_us) == (2_000_000, 14_000_000, 16_000_000)
    assert [(c.cid, c.mask, c.connect_us) for c in long.conns] == \
        [(c.cid, c.mask, c.connect_us) for c in drawn.conns]


def test_cut_text_is_no_plan():
    text = gen_plan.text(gate.draw(1, 1))
    with pytest.raises(ValueError):
        gen_plan.header(text[: len(text) // 2])


def test_gate_is_the_hubs():
    hub = Path.home() / "Renode_Lab_DT-factory/factory/plans/streamgate/gate.py"
    if not hub.is_file():
        pytest.skip("no hub checkout")
    assert (ROOT / "trusted/model/gate.py").read_bytes() == hub.read_bytes()
