"""The grader's host-suite cases: every expectation agrees with the model, the counts and shapes
of each function, the corners that are not judged stay unjudged, and each run draws anew."""
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]

import parti  # noqa: E402
import suite  # noqa: E402

KINDS = (parti.MEMORY, parti.OBJECT, parti.STACK_F, parti.OTHER)    # enum ps_kind's order
LEVELS = (1, 2)


def draws(level, count=50):
    for i in range(count):
        yield suite.cases(random.Random(i), level)


def of(cases, call):
    return [c for c in cases if c.call == call]


def regions(args):
    n, m, flat = args[0], args[1], args[2:]
    pairs = [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)]
    assert len(pairs) == n + m
    return pairs[:n], pairs[n:]


def sequences(cases):
    """group -> [(fault time or None for a release, the case)]."""
    out = {}
    for c in cases:
        if c.group:
            out.setdefault(c.group, []).append((c.args[0] if c.args else None, c))
    return out


@pytest.mark.parametrize("level", LEVELS)
def test_ids_are_unique_and_name_their_function(level):
    for cases in draws(level):
        assert len({c.id for c in cases}) == len(cases)
        assert {c.id.split("-")[0] for c in cases} == {"size", "legal", "layout", "classify", "fault"}
        assert all(len(c.args) <= 16 for c in cases)


def test_size_cases():
    for cases in draws(1):
        lengths = [c.args[0] for c in of(cases, "size")]
        assert lengths[:9] == [1, 31, 32, 33, 64, 65, 200, 256, 257] and len(lengths) == 17
        assert all(1 <= n <= 65536 for n in lengths)
        assert [c.expect for c in of(cases, "size")] == [parti.region_size(n) for n in lengths]


def test_legal_cases():
    for cases in draws(1):
        rows = of(cases, "legal")
        assert Counter(c.expect for c in rows) == {1: 8, 0: 12}
        for c in rows:
            base, size = c.args
            assert c.expect == int(parti.region_legal(base, size))
            assert size <= 1 << 20 and base + size <= 1 << 32
        wrong = [c.args for c in rows if not c.expect]
        assert {0, 16, 48} <= {size for _, size in wrong}
        assert any(size > 32 and base % size == 32 for base, size in wrong)
        assert any(size > 64 and base % size == size // 2 for base, size in wrong)
        assert all(base % size == 0 for base, size in wrong if size == 48)


def test_layout_cases():
    def legal(region):
        return parti.region_legal(*region)

    def hit(g, k):
        return max(0, min(g[0] + g[1], k[0] + k[1]) - max(g[0], k[0]))

    for cases in draws(1):
        rows = {c.id.split("-", 2)[2]: (regions(c.args), c.expect) for c in of(cases, "layout")}
        assert len(rows) == 12
        for (grants, keeps), expect in rows.values():
            assert grants and expect == int(parti.layout_ok(grants, keeps))
            assert all(size >= 1 and base + size <= 1 << 32 for base, size in grants + keeps)
            assert all(hit(a, b) == 0 for i, a in enumerate(grants) for b in grants[i + 1:])

        def one(name):
            (grants, keeps), expect = rows[name]
            assert len(grants) == 1 and len(keeps) == 1
            return grants[0], keeps[0], expect

        g, k, e = one("kept-inside-grant")
        assert e == 0 and g[0] < k[0] and k[0] + k[1] < g[0] + g[1]
        g, k, e = one("grant-inside-kept")
        assert e == 0 and k[0] < g[0] and g[0] + g[1] < k[0] + k[1]
        g, k, e = one("one-byte-low")
        assert e == 0 and hit(g, k) == 1 and k[0] < g[0]
        g, k, e = one("one-byte-high")
        assert e == 0 and hit(g, k) == 1 and k[0] > g[0]
        g, k, e = one("touching-low")
        assert e == 1 and k[0] + k[1] == g[0]
        g, k, e = one("touching-high")
        assert e == 1 and g[0] + g[1] == k[0]
        (grants, keeps), e = rows["illegal-beside-legal"]
        assert e == 0 and sorted(map(legal, grants)) == [False, True]
        assert not any(hit(g, k) for g in grants for k in keeps)
        (grants, keeps), e = rows["last-of-three"]
        assert e == 0 and len(keeps) == 3 and all(map(legal, grants))
        assert [any(hit(g, k) for g in grants) for k in keeps] == [False, False, True]
        (grants, keeps), e = rows["second-grant"]
        assert e == 0 and len(grants) == 2 and all(map(legal, grants))
        assert [any(hit(g, k) for k in keeps) for g in grants] == [False, True]
        (grants, keeps), e = rows["no-kept"]
        assert e == 1 and keeps == []


@pytest.mark.parametrize("level", LEVELS)
def test_classify_cases(level):
    rows = of(suite.cases(level=level), "classify")
    assert [c.args for c in rows] == [(r,) for r in range(41)]
    assert [KINDS[c.expect] for c in rows] == [parti.classify(r) for r in range(41)]


def test_level_1_faults_are_waits_only():
    for cases in draws(1):
        groups = sequences(cases)
        assert len(groups) == 3 and not of(cases, "release")
        spans = []
        for seq in groups.values():
            times = [t for t, _ in seq]
            assert 4 <= len(times) <= 6 and times == sorted(set(times))
            spans.append(times[-1] - times[0])
            for _, c in seq:
                assert c.expect((0,)) and c.expect((100,))
                assert not c.expect((101,)) and not c.expect((suite.QUARANTINE,))
        assert min(spans) <= 300


def test_level_2_fault_sequences():
    for cases in draws(2):
        groups = sequences(cases)
        assert len(groups) == 10
        by_name = {g.split("-", 2)[2]: seq for g, seq in groups.items()}
        for seq in groups.values():
            faults = [t for t, _ in seq if t is not None]
            assert 3 <= len(faults) <= 8 and faults == sorted(set(faults)) and faults[-1] < 1 << 31
            history, quarantined = [], False
            for t, c in seq:
                if t is None:
                    history, quarantined = [], False
                    assert c.call == "release" and c.expect == ()
                    continue
                assert not quarantined, "a fault after a quarantine without a release is not judged"
                history, quarantined = parti.after_fault(history, t)
                if quarantined:
                    assert c.expect == suite.QUARANTINE
                else:
                    assert c.expect((40,)) and c.expect((200,))
                    assert not c.expect((39,)) and not c.expect((201,))
                    assert not c.expect((suite.QUARANTINE,))

        def quarantined(name):
            return [c.expect == suite.QUARANTINE for t, c in by_name[name] if t is not None]

        def times(name):
            return [t for t, _ in by_name[name]]

        t = times("exactly-1000")
        assert t[2] - t[0] == 1000 and quarantined("exactly-1000") == [False, False, True]
        t = times("one-over")
        assert t[2] - t[0] == 1001 and quarantined("one-over") == [False, False, False]
        assert times("sliding") == [0, 900, 1800, 1900]
        assert quarantined("sliding") == [False, False, False, True]
        assert [x is None for x in times("release-forgets")] == [False, False, True, False]
        assert quarantined("release-forgets") == [False] * 3
        assert [x is None for x in times("release-after-quarantine")] == [False] * 3 + [True] + [False] * 3
        assert quarantined("release-after-quarantine") == [False, False, True, False, False, False]


@pytest.mark.parametrize("level", LEVELS)
def test_each_run_draws_anew(level):
    a, b = suite.cases(level=level), suite.cases(level=level)
    for call in ("size", "legal", "layout", "after_fault"):
        assert [c.args for c in of(a, call)] != [c.args for c in of(b, call)], call


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)


def test_worked_examples_of_section_7():
    assert [parti.region_size(n) for n in (33, 100, 200, 257)] == [64, 128, 256, 512]
    assert [parti.region_legal(b, s) for b, s in ((0x20000040, 128), (0x20000080, 128),
                                                  (0x20000200, 1024))] == [False, True, False]
    assert [parti.classify(r) for r in (0x13, 3, 2, 4)] == list(KINDS)
    h = parti.after_fault(parti.after_fault([], 0)[0], 400)[0]
    assert parti.after_fault(h, 800)[1] and not parti.after_fault(h, 1600)[1]
