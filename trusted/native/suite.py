"""Cases of the host suite and what they expect. No participant code here.

A test asks only what the statement says: a servo is judged by its direction and by what it has learned,
not by its gains; a filter by offsets that no two late messages in eight can move. Numbers are drawn
per run, so that a table copied from an earlier report is worth nothing.
"""

from __future__ import annotations

import random
import re
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import gs_plan as p  # noqa: E402
from labkit.hostjudge import Case, CaseResult, Verdict  # noqa: E402
from labkit.hostjudge import judge as _kit_judge  # noqa: E402
from labkit.hostjudge import not_built as _kit_not_built  # noqa: E402

NO_ID = bytes(10)


def _parsed(kind: int, domain: int, seq: int, corr: int, source: bytes, ns: int, requester: bytes = NO_ID,
            grade: p.Grade | None = None) -> tuple:
    g = (grade.priority1, grade.clock_class, grade.accuracy, grade.variance, grade.priority2, grade.identity) \
        if grade else (0, 0, 0, 0, 0, bytes(8))
    return (0, kind, domain, seq, corr, source, ns, requester, *g)


def _parse_cases(r: random.Random) -> list[Case]:
    out = []
    source, me = r.randbytes(10), r.randbytes(10)
    ns = (p.EPOCH_2026 + r.randrange(10**7)) * p.S + r.randrange(p.S)
    grade = p.Grade(*(r.randrange(256) for _ in range(3)), r.randrange(256, 65536), r.randrange(256), r.randbytes(8))
    good: dict[str, tuple[bytes, tuple]] = {}
    for name, kind, length in (("sync", p.SYNC, 44), ("follow-up", p.FOLLOW_UP, 44), ("delay-resp", p.DELAY_RESP, 54),
                               ("announce", p.ANNOUNCE_MSG, 64)):
        seq, corr, domain = r.randrange(300, 65536), r.randrange(300, 300_000), r.randrange(1, 256)
        frame = p.header(kind, length, source, seq, domain=domain, corr=corr * 65536 + r.randrange(65536))
        p.put_time(frame, 34, ns)
        frame[0] |= r.randrange(1, 16) << 4         # the upper half is not ours to read
        if kind == p.DELAY_RESP:
            frame[44:54] = me
        if kind == p.ANNOUNCE_MSG:
            frame[47:61] = grade.body()
        good[name] = bytes(frame), _parsed(kind, domain, seq, corr, source, ns, me if kind == p.DELAY_RESP else NO_ID,
                                           grade if kind == p.ANNOUNCE_MSG else None)
    out += [Case(f"parse-{name}", "parse", (frame,), want) for name, (frame, want) in good.items()]

    def refused(values: tuple) -> bool:
        return values[0] == -1

    for name, (frame, _) in good.items():
        out.append(Case(f"parse-{name}-one-byte-short", "parse", (frame[:-1],), refused, show="a cut message must be refused"))
    sync = bytearray(good["sync"][0])
    for name, at, value in (("version-1", 1, 1), ("unknown-type", 0, 0x0C), ("length-field-wrong", 3, 43)):
        bad = bytearray(sync)
        bad[at] = value
        out.append(Case(f"parse-{name}", "parse", (bytes(bad),), refused, show="it must be refused"))
    out.append(Case("parse-empty", "parse", (b"",), refused, show="it must be refused"))
    seq = r.randrange(300, 65536)
    want = bytearray(p.header(p.DELAY_REQ, 54, me, seq))
    want[44:54] = source
    out.append(Case("build-delay-req", "request", (me, source, seq), bytes(want)))
    return out


class _Exchange:
    """Writes the calls of one exchange."""

    def __init__(self, r: random.Random, group: str) -> None:
        self.r, self.group, self.n = r, group, 0
        self.me, self.master = r.randbytes(9) + b"\x01", r.randbytes(9) + b"\x01"
        self.seq, self.req = r.randrange(300, 65000), r.randrange(300, 65000)
        self.t1 = (p.EPOCH_2026 + r.randrange(10**7)) * p.S + r.randrange(p.S)
        self.t2 = self.t1 + r.randrange(10**4, 10**9)
        self.t3 = self.t2 + r.randrange(10**6, 10**7)
        self.t4 = self.t3 + r.randrange(-10**8, 10**8)
        self.corr = [r.randrange(2000, 300_000) for _ in range(3)]
        self.cases = [self.case("start", "x_start", (self.me, self.master), ())]

    def case(self, name: str, call: str, args: tuple, want) -> Case:
        self.n += 1
        return Case(f"{self.group}-{self.n}-{name}", call, args, want, group=self.group)

    def rx(self, name: str, kind: int, want: tuple, *, seq: int, corr: int = 0, time: int = 0, stamp: int = 0,
           domain: int = 0, source: bytes | None = None, requester: bytes = NO_ID) -> None:
        self.cases.append(self.case(name, "x_rx", (kind, domain, seq, corr, source or self.master, time, requester, stamp), want))

    def sync(self, name: str = "sync", want: tuple = (0, 0, 0, 0), **kw) -> None:
        self.rx(name, p.SYNC, want, **{"seq": self.seq, "corr": self.corr[0], "stamp": self.t2, **kw})

    def follow(self, name: str = "follow-up", want: tuple = (1, 0, 0, 0), **kw) -> None:
        self.rx(name, p.FOLLOW_UP, want, **{"seq": self.seq, "corr": self.corr[1], "time": self.t1, **kw})

    def sent(self) -> None:
        self.cases.append(self.case("request-sent", "x_sent", (self.req, self.t3), ()))

    def answer(self, name: str = "delay-resp", want: tuple | None = None, **kw) -> None:
        done = (0, 1, self.t2 - self.t1 - self.corr[0] - self.corr[1], self.t4 - self.t3 - self.corr[2])
        self.rx(name, p.DELAY_RESP, want or done, **{"seq": self.req, "corr": self.corr[2], "time": self.t4,
                                                     "requester": self.me, **kw})


NOTHING = (0, 0, 0, 0)


def _exchange_cases(r: random.Random) -> list[Case]:
    out = []
    x = _Exchange(r, "exchange")
    x.sync(), x.follow(), x.sent(), x.answer()
    x.answer("same-answer-again", NOTHING)
    out += x.cases

    x = _Exchange(r, "not-mine")
    other = x.master[:7] + bytes([x.master[7] ^ 1]) + x.master[8:]
    port = x.me[:9] + bytes([x.me[9] + 1])
    x.sync()
    x.sync("sync-of-domain-1", domain=1, stamp=x.t2 + 10**6, source=None)
    x.sync("sync-of-another-clock", source=other, stamp=x.t2 + 10**6)
    x.follow("follow-up-with-the-id-before", NOTHING, seq=x.seq - 1, time=x.t1 - p.DT)
    x.follow("follow-up-of-domain-1", NOTHING, domain=1, time=x.t1 + p.MS)
    x.follow("follow-up-of-another-clock", NOTHING, source=other, time=x.t1 + p.MS)
    x.follow()
    x.sent()
    x.answer("answer-to-another-port", NOTHING, requester=port, time=x.t4 + p.PORT_OFF)
    x.answer("answer-to-the-request-before", NOTHING, seq=x.req - 1, time=x.t4 - p.DT)
    x.answer("answer-of-another-clock", NOTHING, source=other, time=x.t4 + p.MS)
    x.answer()
    out += x.cases

    x = _Exchange(r, "lost-messages")
    x.follow("follow-up-without-sync", NOTHING)
    x.sync()
    x.seq += 1                                      # its Follow_Up never came
    x.sync("next-sync")
    x.follow(), x.sent(), x.answer()
    x.cases.append(x.case("start-again", "x_start", (x.me, x.master), ()))
    x.answer("answer-from-before-the-start", NOTHING)
    out += x.cases

    offset, delay = r.randrange(-10**9, 10**9), r.randrange(6000, 20000)
    for sign in (1, -1):
        want = sign * offset
        out.append(Case(f"offset-{'ahead' if sign > 0 else 'behind'}", "offset", (delay + sign * offset, delay - sign * offset),
                        lambda v, want=sign * offset: abs(v[0] - want) <= 1,
                        show=f"offset {want} within 1 ns (clock ahead of the master: positive)"))
    return out


def _servo_cases(r: random.Random) -> list[Case]:
    first = r.choice((-1, 1)) * r.randrange(10**8, 10**9)
    out = [Case("servo-first-offset", "servo_run", (first, 1), (1, -first, 0), group="servo", show="the first offset is removed by a step")]
    for name, sign in (("ahead", 1), ("behind", -1)):
        g = f"servo-{name}"
        size = sign * r.randrange(900, 1100)
        out += [Case(f"{g}-step", "servo_run", (first, 1), lambda v: v[0] == 1, group=g,
                     show="a step removes the first offset (step=1)"),
                Case(f"{g}-direction", "servo_run", (size, 1), lambda v, s=sign: v[0] == 0 and v[2] * s < 0, group=g,
                     show="no step and a rate of the opposite sign to the offset"),
                Case(f"{g}-learns", "servo_run", (size, 40), lambda v, s=sign: v[0] == 0 and v[2] * s < 0, group=g,
                     show="no step and a rate of the opposite sign after 40 offsets of one sign"),
                Case(f"{g}-remembers", "servo_run", (0, 1), lambda v, s=sign: v[0] == 0 and v[2] * s < -400, group=g,
                     show="no step and |rate| > 400 ppb after 40 offsets of one sign, with a zero offset")]
    return out


GOOD_OFFSETS = 120  # 15 s of Syncs: the statement gives a node 15 s to its first LOCKED and names no count


def _quality_cases(r: random.Random) -> list[Case]:
    small, large = r.randrange(0, 100), r.randrange(5000, 9000)
    return [
        Case("quality-first-sample", "quality_run", (r.randrange(10**8, 10**9), 1), 0, group="quality"),
        Case("quality-good", "quality_run", (-small, GOOD_OFFSETS), 1, group="quality",
             show=f"{GOOD_OFFSETS} small offsets, 15 s of them: LOCKED"),
        Case("quality-bad", "quality_run", (-large, 3), lambda v: v[0] in (0, 2), group="quality",
             show="3 offsets above 5 us: not LOCKED (UNSYNC 0 or HOLDOVER 2)"),
        Case("quality-good-again", "quality_run", (small, GOOD_OFFSETS), 1, group="quality"),
    ]


def _level2_cases(r: random.Random) -> list[Case]:
    out = []
    base = [r.randrange(100, 200), 6, 0x21, r.randrange(1, 200) * 256 + 255, r.randrange(100, 200), r.randbytes(7) + b"\x50"]

    def grade(values: list) -> bytes:
        return p.Grade(*values).body()

    for i, name in enumerate(p.FIELDS):
        worse = list(base)
        for j in range(5):
            worse[j] += 1 if j == i else -1 if j > i else 0
        worse[5] = base[5][:7] + (b"\x51" if i == 5 else b"\x4f")
        out += [Case(f"compare-{name}-better", "compare", (grade(base), grade(worse)), -1, show="a is better"),
                Case(f"compare-{name}-worse", "compare", (grade(worse), grade(base)), 1, show="b is better")]
    a, b = r.randbytes(9) + b"\x01", r.randbytes(9) + b"\x01"
    second = list(base)
    second[0] += 1
    now = r.randrange(10_000, 100_000)
    out += [
        # Announces are 500 ms apart. A design may wait for a second Announce before it trusts a master (IEEE 1588 does).
        Case("masters-nobody", "m_best", (now,), (0, b""), group="masters"),
        Case("masters-second-announces", "m_announce", (b, grade(second), now + 0), (), group="masters"),
        Case("masters-second-announces-twice", "m_announce", (b, grade(second), now + 500), (), group="masters"),
        Case("masters-only-one", "m_best", (now + 501,), (1, b), group="masters"),
        Case("masters-better-announces", "m_announce", (a, grade(base), now + 800), (), group="masters"),
        Case("masters-second-at-1000", "m_announce", (b, grade(second), now + 1000), (), group="masters"),
        Case("masters-better-announces-twice", "m_announce", (a, grade(base), now + 1300), (), group="masters"),
        Case("masters-better-one", "m_best", (now + 1301,), (1, a), group="masters"),
        Case("masters-second-at-1500", "m_announce", (b, grade(second), now + 1500), (), group="masters"),
        Case("masters-second-at-2000", "m_announce", (b, grade(second), now + 2000), (), group="masters"),
        Case("masters-one-announce-lost", "m_best", (now + 1300 + 1010,), (1, a), group="masters", show="one lost Announce is no loss"),
        Case("masters-second-at-2500", "m_announce", (b, grade(second), now + 2500), (), group="masters"),
        Case("masters-second-at-3000", "m_announce", (b, grade(second), now + 3000), (), group="masters"),
        Case("masters-second-at-3500", "m_announce", (b, grade(second), now + 3500), (), group="masters"),
        Case("masters-better-one-gone", "m_best", (now + 1300 + 2500,), (1, b), group="masters", show="silent for 2.5 s: gone"),
        Case("masters-all-gone", "m_best", (now + 3500 + 2500,), (0, b""), group="masters"),
    ]
    ms, sm, asym = r.randrange(6000, 20000), r.randrange(6000, 20000), r.randrange(1500, 4000)
    offset = (ms - sm) // 2 - asym
    late = {4: (150_000, 0), 5: (0, 120_000), 9: (90_000, 170_000), 11: (60_000, 0), 14: (0, 50_000)}
    for i in range(24):
        extra = late.get(i % 16, (0, 0)) if i >= 8 else (0, 0)
        out.append(Case(f"filter-{i:02d}" + ("-late" if any(extra) else ""), "filter_one",
                        (ms + extra[0], sm + extra[1], asym), lambda v: v[0] == 0 or abs(v[1] - offset) <= 300,
                        group="filter", show=f"usable=0 or offset {offset} within 300 ns (late messages must not move it)"))
    out.append(Case("filter-answers", "filter_one", (ms, sm, asym), lambda v: v[0] == 1 and abs(v[1] - offset) <= 300,
                    group="filter", show=f"usable=1 and offset {offset} within 300 ns (no late message)"))
    out += [
        Case("hold-step", "servo_run", (10**8, 1), lambda v: v[0] == 1, group="hold"),
        Case("hold-learn", "servo_run", (1000, 40), lambda v: v[2] < 0, group="hold"),
        Case("hold-rate", "hold", (), lambda v: v[0] < -400, group="hold",
             show="the learned rate is kept: below -400 ppb"),
        Case("lost-before-lock", "lost", (), 0, group="lost", show="never locked: UNSYNC (0)"),
        Case("lost-lock", "quality_run", (10, GOOD_OFFSETS), 1, group="lost"),
        Case("lost-after-lock", "lost", (), 2, group="lost", show="HOLDOVER (2)"),
    ]
    return out


def cases(level: int, r: random.Random) -> list[Case]:
    out = _parse_cases(r) + _exchange_cases(r) + _servo_cases(r) + _quality_cases(r)
    return out + _level2_cases(r) if level == 2 else out


_SIGNAL = re.compile(r"^the process was killed by signal (\d+)$")
_EXIT = re.compile(r"^the process left with exit code (-?\d+)$")


def _values_text(values: tuple) -> str:
    text = ", ".join(v.hex() if isinstance(v, (bytes, bytearray)) else str(v) for v in values) or "nothing"
    return text if len(text) <= 120 else text[:119] + "\u2026"


def _expected_text(case: Case) -> str:
    if callable(case.expect):
        return case.show or "a value that satisfies the case"
    want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
    text = _values_text(want)
    return f"{text} ({case.show})" if case.show else text


def _signal_name(number: int) -> str:
    try:
        return signal.Signals(number).name
    except ValueError:
        return f"signal {number}"


def _got_text(result: CaseResult) -> str:
    if result.values is not None:
        return _values_text(result.values)
    match = _SIGNAL.match(result.detail)
    if match:
        number = int(match.group(1))
        return f"killed by signal {number} ({_signal_name(number)})"
    match = _EXIT.match(result.detail)
    if match:
        return f"exit code {match.group(1)}"
    return result.detail


def _shape(cases: list[Case], verdict: Verdict) -> Verdict:
    """Every failure line says what the case expected and what came back, and a crash names its signal."""
    by_id = {case.id: case for case in cases}
    out = []
    for result in verdict.results:
        if result.ok:
            out.append(result)
            continue
        detail = f"expected {_expected_text(by_id[result.id])}, got {_got_text(result)}"
        out.append(CaseResult(result.id, False, detail, result.values))
    return Verdict(out, verdict.log)


def judge(box, cases, *args, **kwargs) -> Verdict:
    return _shape(cases, _kit_judge(box, cases, *args, **kwargs))


def not_built(cases, outcome) -> Verdict:
    return _shape(cases, _kit_not_built(cases, outcome))
