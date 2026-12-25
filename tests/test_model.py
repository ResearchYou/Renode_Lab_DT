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
                parts = [p.level_db, p.whine_db, *(db for _, db in gv_plan.HUM_DB[1])]
                assert abs(level - 10 * checks.math.log10(sum(10 ** (db / 10) for db in parts))) < 0.1
    assert len(shifts) > 6


def test_the_loud_passage_needs_the_limits():
    plan = gv_plan.Plan(5)
    p = next(p for p in plan.passages if p.kind == "loud")
    sums = checks.exact(plan.capture[p.start:p.end], H)
    over = sum(1 for v in sums if not -32768 <= v / 32768 <= 32767) / len(sums)
    assert over > 0.2 and max(sums) / 32768 > 1.1 * 32767


def test_the_events_of_level_2_stay_in_their_ranges():
    for seed in range(1, 1001):
        plan = gv_plan.Plan.__new__(gv_plan.Plan)
        plan.gains, plan.losses = [], []
        plan._events(gv_plan.random.Random(seed))
        values = [gv_plan.UNITY, *(g for _, g in plan.gains)]
        assert all(a != b for a, b in zip(values, values[1:])) and set(values) <= {1024, 2048, 4096, 8192}
        assert values[1] < gv_plan.UNITY and {1024, 8192} in [{a, b} for a, b in zip(values, values[1:])]
        times = [t for t, _ in plan.gains]
        assert 7000 <= times[0] < 7300 and all(8328 + 8 < t < 11900 for t in times[1:]) and times == sorted(times)
        (first, a, m), (second, b, n) = plan.losses
        assert 12400 < first < second - 1000 < second < 15000 and a < 8 <= b and 30 <= min(m, n) and max(m, n) <= 60
        assert min(a % 8, b % 8) in (1, 2) and max(a % 8, b % 8) in (4, 5, 6)


def test_the_exact_notch_is_the_formula():
    x = [float((37 * i) % 2001 - 1000) for i in range(500)]
    b0, b1, a2 = checks.NOTCH[50]
    y = []
    for n, v in enumerate(x):
        past = lambda s, k: s[n - k] if n >= k else 0.0  # noqa: E731
        y.append(b0 * v + b1 * past(x, 1) + b0 * past(x, 2) - b1 * past(y, 1) - a2 * past(y, 2))
    assert max(abs(a - b) for a, b in zip(checks.notched(x, 1), y)) < 1e-6
    state = {}
    assert checks.notched(x[:200], 1, state) + checks.notched(x[200:], 1, state) == checks.notched(x, 1)


def test_a_loss_starts_the_codec_again_at_half_0():
    capture = array("h", [(37 * i) % 20011 - 10000 for i in range(8192)])
    codec = loopback(capture, losses=[(100, 11, 40)], gains=[(300, 1024)])
    lost = next(int(e.split()[1]) for e in codec.events if e.startswith("LOST"))
    back = next(int(e.split()[1]) for e in codec.events if e.startswith("BACK"))
    assert 100 <= lost < 116 and back == lost + 40 and codec.gain == 1024
    fills = [e.split()[1:] for e in codec.events if e.startswith("FILL")]
    assert next(half for half, tick in fills if int(tick) > back) == "0"
    assert not any(codec.dac[16 * (lost + 1):16 * (back + 1)])
    # 240 samples after the first burst the sound is 256 samples late again.
    new = 16 * (back + 1) + checks.MUTED
    assert codec.dac[new:] == capture[new - 256:len(codec.dac) - 256] and codec.dac[new - 1] != capture[new - 257]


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


def loopback(plan, touch=False, **events):
    memory, raised = Loopback(), []
    codec = Codec(plan, memory, lambda level: raised.append(level) if level else None, **events)
    codec.buffers(1, 2)
    codec.run()
    while codec.tick < codec.bursts:
        codec.burst()
        if raised:
            raised.clear()
            flags = codec.status()
            if flags & 4:
                memory.write(2, 0, array("h", bytes(512)))
                continue
            half = 0 if flags & 1 else 1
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

    seed, level = int(name.rsplit("-", 1)[1]), 2 if name.startswith("l2_") else 1
    lines = (RECORDED / f"{name}.events").read_text().splitlines()
    digests = dict(line.split() for line in (RECORDED / f"{name}.sha256").read_text().splitlines())
    plan = gv_plan.Plan(seed, level)
    assert hashlib.sha256(plan.capture.tobytes()).hexdigest() == digests["capture.s16"]
    tree = host_twin.ROOT / f"reference/firmware-l{level}"
    codec = host_twin.run(host_twin.build(tree, tmp_path), plan, tmp_path)
    assert hashlib.sha256(codec.dac.tobytes()).hexdigest() == digests["dac.s16"]
    clean = [" ".join(e.split()[:2]) if e.startswith("DONE") else e for e in lines]
    assert [" ".join(e.split()[:2]) if e.startswith("DONE") else e for e in codec.events] == clean
