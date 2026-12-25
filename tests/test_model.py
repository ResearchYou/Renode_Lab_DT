"""The recording, the exact filter and the Python codec."""

import hashlib
from array import array
from fractions import Fraction
from pathlib import Path

import checks
import gv_plan
import pytest
from codec_twin import Codec
from suite import H

RECORDED = Path(__file__).parent / "recorded"


def test_the_filter_is_the_one_of_the_statement():
    assert len(H) == checks.DELAY // 4 - 1 and H == H[::-1]
    assert sum(map(abs, H)) == 63958 and 63958 * 32768 + 2**14 < 2**31


def test_the_drawn_values_stay_in_their_ranges():
    shifts = set()
    for seed in range(1, 13):
        plan = gv_plan.Plan(seed)
        assert 5000 <= plan.whine_hz <= 7000 and 700 <= plan.square_hz <= 1100
        starts = [p.start for p in plan.passages]
        assert starts[0] == 0 and plan.passages[-1].end == plan.samples == len(plan.capture)
        assert all(a.end == b.start for a, b in zip(plan.passages, plan.passages[1:]))
        assert {s % gv_plan.BLOCK for s in starts[1:]} != {0} and len({s % gv_plan.BLOCK for s in starts[1:]}) == 1
        shifts.add(starts[1] % gv_plan.BLOCK)
        assert plan.capture == gv_plan.Plan(seed).capture
        for p in plan.passages:
            level = gv_plan.rms_db(plan.capture[p.start:p.end])
            if p.kind == "silence":
                assert level == -180
            if p.kind == "announcement":
                both = 10 * checks.math.log10(10 ** (p.level_db / 10) + 10 ** (p.whine_db / 10))
                assert abs(level - both) < 0.1
    assert len(shifts) > 6


def test_the_loud_passage_needs_the_limits():
    plan = gv_plan.Plan(5)
    p = next(p for p in plan.passages if p.kind == "loud")
    sums = checks.exact(plan.capture[p.start:p.end], H)
    over = sum(1 for v in sums if not -32768 <= v / 32768 <= 32767) / len(sums)
    assert over > 0.2 and max(sums) / 32768 > 1.1 * 32767


def test_the_exact_filter_is_exact():
    """Against the definition, in fractions."""
    x = [3, -7, 32767, -32768, 11] + [5] * 80
    want = [sum(Fraction(H[k], 32768) * x[n - k] for k in range(63) if n >= k) for n in range(len(x))]
    assert [Fraction(v, 32768) for v in checks.exact(x, H)] == want
    checks.self_test(H)


class Loopback:
    """A firmware that copies: buffers 1 (rx) and 2 (tx) as lists."""

    def __init__(self):
        self.data = {1: array("h", bytes(512)), 2: array("h", bytes(512))}

    def read(self, buffer, first, count):
        return self.data[buffer][first:first + count]

    def write(self, buffer, first, samples):
        self.data[buffer][first:first + len(samples)] = samples


def loopback(plan, touch=False):
    memory, raised = Loopback(), []
    codec = Codec(plan, memory, lambda level: raised.append(level) if level else None)
    codec.buffers(1, 2)
    codec.run()
    while codec.tick < codec.bursts:
        codec.burst()
        if raised:
            raised.clear()
            half = 0 if codec.status() & 1 else 1
            memory.write(2, 128 * half, memory.read(1, 128 * half, 128))
            codec.done(half, codec.tick * 1000.0 + 5)
            if touch:
                memory.data[2][128 * half + 100] ^= 1
    return codec


def test_the_path_through_the_codec_is_256_samples():
    capture = array("h", [(37 * i) % 20011 - 10000 for i in range(4096)])
    codec = loopback(capture)
    assert len(codec.dac) == len(capture) + 16
    assert codec.dac[256:] == capture[:len(codec.dac) - 256] and not any(codec.dac[:256])
    assert codec.events[0] == "BOOT bursts=256" and codec.events[-1] == "END 256"
    assert not any(e.startswith("CHANGED") for e in codec.events)
    changed = [e for e in loopback(capture, touch=True).events if e.startswith("CHANGED")]
    assert len(changed) == sum(1 for e in codec.events if e.startswith("DONE")) - 1     # the last half is never played


@pytest.mark.skipif(not RECORDED.is_dir(), reason="no recorded Renode runs")
@pytest.mark.parametrize("name", sorted(p.stem for p in RECORDED.glob("*.events")) if RECORDED.is_dir() else [])
def test_the_twin_equals_the_recorded_renode_run(name, tmp_path):
    """tests/recorded holds what GaraCodec.cs wrote on the cluster: every event, and a digest of dac.s16."""
    import host_twin

    seed = int(name.rsplit("-", 1)[1])
    lines = (RECORDED / f"{name}.events").read_text().splitlines()
    digests = dict(line.split() for line in (RECORDED / f"{name}.sha256").read_text().splitlines())
    plan = gv_plan.Plan(seed)
    assert hashlib.sha256(plan.capture.tobytes()).hexdigest() == digests["capture.s16"]
    tree = host_twin.ROOT / "reference/firmware-l1"
    codec = host_twin.run(host_twin.build(tree, tmp_path), plan, tmp_path)
    assert hashlib.sha256(codec.dac.tobytes()).hexdigest() == digests["dac.s16"]
    clean = [" ".join(e.split()[:2]) if e.startswith("DONE") else e for e in lines]
    assert [" ".join(e.split()[:2]) if e.startswith("DONE") else e for e in codec.events] == clean
