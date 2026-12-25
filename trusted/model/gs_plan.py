#!/usr/bin/env python3
"""Everything one GridSync run draws: the clocks, the path, every message, every fault.

    plan = Plan(seed=7, node=0, level=2)
    plan.write("plan-0.txt")          # what GridClock.cs executes
    gs_twin.GridClock(plan)           # the same model in Python

There is one generator. The C# model draws nothing and knows no window: it plays the frames of the
plan file. All arithmetic is in integers: ns, and rates in "uppb" (1e-6 ppb = 1e-15). Each stream of
draws has its own generator, so a new draw in one does not move the others.

Times are true time since the start of the run. A tick of the model lasts `tick_ns`, which is not
1 ms: it is off by a drawn 10 to 100 ppm. Interrupts and clock reads happen on ticks, so if ticks were
exact milliseconds a firmware could round the difference of two clock reads to whole
milliseconds and read its own frequency error, without a master.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

US = 1_000
MS = 1_000_000
S = 1_000_000_000
UPPB = 1_000_000
DT = 125 * MS                       # Sync interval, and the step of the crystal's plan
ANNOUNCE = 500 * MS
END = {1: 40 * S, 2: 85 * S}
EPOCH_2026 = 1_767_225_600

RAMP = (18 * S, 28 * S)             # cabinet fan: 2 ppm in 10 s
LOSS_FROM = 5 * S                   # one Follow_Up or Delay_Resp in 20 is lost from here on
CONGESTION = (18 * S, 43 * S)       # level 2; Announces are lost in the same stretch
WRONG_FROM = {1: (28 * S, 29 * S), 2: (23 * S, 23 * S)}
WRONG_LEN = {1: 2 * S, 2: 1600 * MS}
KINDS = ("followup-seq", "resp-port", "resp-seq", "domain", "source")
ROGUES_FROM = 31 * S
ROGUE_LEN = 2 * S
FIELDS = ("priority1", "clock_class", "accuracy", "variance", "priority2", "identity")

DOMAIN_OFF = 1 * MS                 # how wrong the masters are that nobody should follow
SOURCE_OFF = 500 * US
PORT_OFF = 60 * US

SYNC, DELAY_REQ, FOLLOW_UP, DELAY_RESP, ANNOUNCE_MSG = 0x0, 0x1, 0x8, 0x9, 0xB
NAMES = {SYNC: "Sync", DELAY_REQ: "Delay_Req", FOLLOW_UP: "Follow_Up", DELAY_RESP: "Delay_Resp",
         ANNOUNCE_MSG: "Announce"}


# --- the wire format -------------------------------------------------------------------------


def header(kind: int, length: int, source: bytes, seq: int, *, domain: int = 0, corr: int = 0) -> bytearray:
    """34 bytes of header and an empty body. `corr` is the raw correctionField (ns x 65536)."""
    frame = bytearray(length)
    frame[0] = kind
    frame[1] = 2
    frame[2:4] = length.to_bytes(2, "big")
    frame[4] = domain
    frame[6] = 0x02 if kind == SYNC else 0x00       # twoStepFlag
    frame[8:16] = corr.to_bytes(8, "big", signed=True)
    frame[20:30] = source
    frame[30:32] = (seq & 0xFFFF).to_bytes(2, "big")
    return frame


def put_time(frame: bytearray, at: int, ns: int) -> None:
    frame[at:at + 6] = (ns // S).to_bytes(6, "big")
    frame[at + 6:at + 10] = (ns % S).to_bytes(4, "big")


def delay_resp(source: bytes, requester: bytes, seq: int, t4: int, corr: int) -> bytes:
    frame = header(DELAY_RESP, 54, source, seq, corr=corr)
    put_time(frame, 34, t4)
    frame[44:54] = requester
    return bytes(frame)


@dataclass(frozen=True)
class Grade:
    """What an Announce says about its grandmaster; smaller is better, field by field."""

    priority1: int
    clock_class: int
    accuracy: int
    variance: int
    priority2: int
    identity: bytes

    def body(self) -> bytes:
        return (bytes([self.priority1, self.clock_class, self.accuracy]) + self.variance.to_bytes(2, "big")
                + bytes([self.priority2]) + self.identity)


def announce(source: bytes, seq: int, ns: int, grade: Grade) -> bytes:
    frame = header(ANNOUNCE_MSG, 64, source, seq)
    put_time(frame, 34, ns)
    frame[44:46] = (37).to_bytes(2, "big")
    frame[47:61] = grade.body()
    frame[63] = 0x20                                # timeSource: GPS
    return bytes(frame)


# --- the plan --------------------------------------------------------------------------------


@dataclass
class Frame:
    arrival: int                    # true time at the node's port
    deliver: int                    # not before this the interrupt comes
    jitter: int
    data: bytes
    what: str                       # primary, backup, domain, source, rogue-<field>, repeat


@dataclass
class Exchange:
    """What a Delay_Req sent between this Sync and the next one meets."""

    t: int
    lost_fu: bool = False
    lost_resp: bool = False
    q_ms: int = 0
    q_sm: int = 0
    corr: int = 0                   # raw correctionField of the Delay_Resp
    irq: int = 0
    j3: int = 0
    j4: int = 0
    kind: str = "-"                 # resp-port, resp-seq or -


@dataclass
class Master:
    source: bytes
    start: int
    end: int
    off: int


@dataclass
class Window:
    kind: str
    start: int
    end: int


@dataclass
class Plan:
    seed: int
    node: int
    level: int
    frames: list[Frame] = field(default_factory=list)
    exchanges: list[Exchange] = field(default_factory=list)
    masters: list[Master] = field(default_factory=list)
    wrong: list[Window] = field(default_factory=list)
    rogues: list[Window] = field(default_factory=list)
    osc: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.level not in END:
            raise ValueError(f"level must be 1 or 2: {self.level}")
        self.end = END[self.level]
        self._draw_node()
        self._draw_crystal()
        self._draw_windows()
        self._draw_exchanges()
        self._draw_primary()
        if self.level == 2:
            self._draw_backup()
            self._draw_rogues()
        self.frames.sort(key=lambda f: f.deliver)

    def _rng(self, stream: str) -> random.Random:
        return random.Random(f"gridsync/{self.seed}/{self.node}/{self.level}/{stream}")

    def _run_rng(self, stream: str) -> random.Random:
        """Draws that all nodes of a run share."""
        return random.Random(f"gridsync/{self.seed}/{self.level}/{stream}")

    def _draw_node(self) -> None:
        r = self._run_rng("masters")
        self.boot = (EPOCH_2026 + r.randrange(365 * 86400)) * S + r.randrange(S)
        clock = bytes([0x00, 0x80, 0x63, 0xFF, 0xFE, r.randrange(256), r.randrange(256), r.randrange(0x40, 0xB0)])
        self.primary = clock + b"\x00\x01"
        self.impostor = clock[:7] + bytes([clock[7] + 1]) + b"\x00\x01"
        self.backup = clock[:7] + bytes([clock[7] + 0x10]) + b"\x00\x01"
        self.grade = Grade(r.randrange(100, 200), r.choice((6, 7)), r.randrange(0x21, 0x26),
                           r.randrange(0x4000, 0x6000), r.randrange(100, 200), clock)
        self.lost, self.back, self.prim = (self.end + S,) * 3
        if self.level == 2:
            self.lost = r.randrange(44 * S, 46 * S)
            self.back = self.lost + 20 * S
            self.prim = self.back + 10 * S
        self.backup_off = r.randint(-200, 200)
        r = self._rng("node")
        self.own = bytes([0x00, 0x80, 0x63, 0xFF, 0xFE, 0x5A, r.randrange(256), self.node + 1]) + b"\x00\x01"
        self.err0 = r.randint(-S, S)
        self.tick_ns = MS + r.choice((-1, 1)) * r.randint(10, 100)
        self.nvic_hz = 168_000_000 + r.choice((-1, 1)) * 168 * r.randint(10, 100)
        mean = r.randint(6 * US, 20 * US)
        self.asymmetry = r.choice((-1, 1)) * r.randint(1500, 4000) if self.level == 2 else 0
        self.d_ms, self.d_sm = mean + self.asymmetry, mean - self.asymmetry
        self.sync_phase = r.randrange(DT)
        self.announce_phase = r.randrange(ANNOUNCE)
        self.seq0 = 65536 - r.randint(100, 300)     # the sequence id wraps in every run
        self.announce_seq0 = r.randrange(65536)

    def _draw_crystal(self) -> None:
        r = self._rng("crystal")
        value = r.choice((-1, 1)) * r.randint(10_000 * UPPB, 50_000 * UPPB)
        ramp = r.choice((-1, 1)) * 25 * UPPB        # 25 ppb per 125 ms = 2 ppm in 10 s
        for seg in range(self.end // DT + 2):
            if RAMP[0] <= seg * DT < RAMP[1]:
                value += ramp
            # Random walk of 5 ppb per root second: 1.768 ppb per step, 12 uniforms for a normal.
            value += sum(r.randint(-UPPB, UPPB) for _ in range(12)) * 1768 // 2000
            self.osc.append(value)

    def _draw_windows(self) -> None:
        r = self._run_rng("windows")
        start = r.randint(*WRONG_FROM[self.level])
        for kind in r.sample(KINDS, len(KINDS)):
            self.wrong.append(Window(kind, start, start + WRONG_LEN[self.level]))
            start += WRONG_LEN[self.level]
        if self.level == 2:
            for i, name in enumerate(r.sample(FIELDS, len(FIELDS))):
                self.rogues.append(Window(name, ROGUES_FROM + i * ROGUE_LEN, ROGUES_FROM + (i + 1) * ROGUE_LEN))

    def _kind_at(self, t: int) -> str:
        return next((w.kind for w in self.wrong if w.start <= t < w.end), "-")

    @staticmethod
    def _jitter(r: random.Random) -> int:
        """One hardware stamp: +-50 ns in the PHY, then the 8 ns grid of a 125 MHz counter."""
        return (r.randint(-50, 50) + 4) // 8 * 8

    @staticmethod
    def _corr(r: random.Random, ns: int) -> int:
        return ns * 65536 + r.randrange(65536)

    def _draw_exchanges(self) -> None:
        r = self._rng("exchanges")
        hits: dict[str, list[int]] = {"ms": [], "sm": []}
        previous_lost, ordinal = False, 0
        for i in range((self.end - self.sync_phase + DT - 1) // DT):
            e = Exchange(self.sync_phase + i * DT)
            if e.t >= LOSS_FROM and not previous_lost and r.randrange(20) == 0:
                e.lost_fu = r.randrange(2) == 0
                e.lost_resp = not e.lost_fu
            previous_lost = e.lost_fu or e.lost_resp
            if not previous_lost:
                # At most two of any eight consecutive messages of a direction wait. A lost exchange
                # does not wait and does not count, so the rule holds with and without it.
                ordinal += 1
                for way in ("ms", "sm"):
                    recent = [h for h in hits[way] if ordinal - h < 8]
                    if self.level == 2 and CONGESTION[0] <= e.t < CONGESTION[1] and len(recent) < 2 and r.random() < 0.4:
                        recent.append(ordinal)
                        setattr(e, f"q_{way}", r.randint(20 * US, 200 * US))
                    hits[way] = recent
            e.corr = self._corr(r, r.randint(5 * US, 300 * US))
            e.irq = r.randint(50 * US, 500 * US)
            e.j3, e.j4 = self._jitter(r), self._jitter(r)
            kind = self._kind_at(e.t)
            e.kind = kind if kind.startswith("resp-") else "-"
            self.exchanges.append(e)

    def _pair(self, r: random.Random, t: int, source: bytes, seq: int, what: str, *, off: int = 0, domain: int = 0,
              queue: int = 0, gap: int = 2 * MS, lost_fu: bool = False) -> Frame:
        """A Sync that leaves at `t` and its Follow_Up about `gap` later. Returns the Follow_Up."""
        residence = r.randint(5 * US, 300 * US)
        first = r.randint(2 * US, residence - 2 * US)
        arrival = t + self.d_ms + residence + queue
        sync = header(SYNC, 44, source, seq, domain=domain, corr=self._corr(r, first))
        self.frames.append(Frame(arrival, arrival + r.randint(50 * US, 500 * US), self._jitter(r), bytes(sync), what))
        follow = header(FOLLOW_UP, 44, source, seq, domain=domain, corr=self._corr(r, residence - first))
        put_time(follow, 34, self.boot + t + off + self._jitter(r))
        at = t + gap + r.randint(0, 100 * US)
        frame = Frame(at, at + r.randint(50 * US, 100 * US), 0, bytes(follow), what)
        if not lost_fu:
            self.frames.append(frame)
        return frame

    def _present(self, t: int) -> bool:
        return t < self.lost or t >= self.prim

    def _draw_primary(self) -> None:
        r, wrong = self._rng("primary"), self._rng("wrong")
        sign = wrong.choice((-1, 1))
        self.masters.append(Master(self.primary, 0, self.lost, 0))
        if self.level == 2:
            self.masters.append(Master(self.primary, self.prim, self.end + S, 0))
        previous: Frame | None = None
        for i, e in enumerate(self.exchanges):
            if not self._present(e.t):
                previous = None
                continue
            seq = self.seq0 + i
            follow = self._pair(r, e.t, self.primary, seq, "primary", queue=e.q_ms, gap=2500 * US, lost_fu=e.lost_fu)
            kind = self._kind_at(e.t)
            # Wrong messages arrive after the right Sync and before the right Follow_Up.
            if kind == "followup-seq" and previous is not None:
                at = e.t + 2 * MS
                self.frames.append(Frame(at, at + 100 * US, 0, previous.data, "repeat"))
            elif kind == "domain":
                self._pair(wrong, e.t + 800 * US, self.primary, seq, "domain", off=sign * DOMAIN_OFF, domain=1,
                           gap=1200 * US)
            elif kind == "source":
                self._pair(wrong, e.t + 800 * US, self.impostor, seq, "source", off=sign * SOURCE_OFF, gap=1200 * US)
            previous = follow
        previous_lost = False
        for k, t in enumerate(range(self.announce_phase, self.end, ANNOUNCE)):
            previous_lost = (self.level == 2 and CONGESTION[0] <= t < CONGESTION[1] and not previous_lost
                             and r.randrange(4) == 0)
            if self._present(t) and not previous_lost:
                self._announce(r, t, self.primary, self.announce_seq0 + k, self.grade, "primary")

    def _announce(self, r: random.Random, t: int, source: bytes, seq: int, grade: Grade, what: str, off: int = 0) -> None:
        arrival = t + self.d_ms
        self.frames.append(Frame(arrival, arrival + r.randint(50 * US, 500 * US), 0,
                                 announce(source, seq, self.boot + t + off, grade), what))

    def _draw_backup(self) -> None:
        """The second station: same grade, larger identity. It stays on when the primary is back."""
        r = self._rng("backup")
        self.masters.append(Master(self.backup, self.back, self.end + S, self.backup_off))
        grade = Grade(**{**self.grade.__dict__, "identity": self.backup[:8]})
        for i, e in enumerate(self.exchanges):
            if e.t + 60 * MS >= self.back:
                self._pair(r, e.t + 60 * MS, self.backup, 500 + i, "backup", off=self.backup_off, gap=2500 * US,
                           lost_fu=e.lost_fu)
        for k, t in enumerate(range(self.back + r.randrange(ANNOUNCE), self.end, ANNOUNCE)):
            self._announce(r, t, self.backup, k, grade, "backup", self.backup_off)

    def rogue_grade(self, name: str) -> Grade:
        """Equal to the primary before the field, worse by one in it, better in every later one."""
        at = FIELDS.index(name)
        values = dict(self.grade.__dict__)
        for i, other in enumerate(FIELDS[:-1]):
            values[other] += 1 if i == at else -1 if i > at else 0
        last = self.primary[7]
        values["identity"] = self.primary[:7] + bytes([last + 1 if name == "identity" else last - 1 - at])
        return Grade(**values)

    def _draw_rogues(self) -> None:
        r = self._rng("rogues")
        for window in self.rogues:
            grade, off = self.rogue_grade(window.kind), r.choice((-1, 1)) * SOURCE_OFF
            source, what = grade.identity + b"\x00\x01", f"rogue-{window.kind}"
            self.masters.append(Master(source, window.start, window.end, off))
            seq = r.randrange(60000)
            for k in range(4):
                self._announce(r, window.start + 50 * MS + k * ANNOUNCE, source, k, grade, what, off)
            for i, e in enumerate(self.exchanges):
                if window.start <= e.t + 30 * MS < window.end:
                    self._pair(r, e.t + 30 * MS, source, seq + i, what, off=off, gap=2500 * US)

    # --- the file GridClock.cs plays -----------------------------------------------------------

    def text(self) -> str:
        out = [f"GRIDSYNC-PLAN 1 seed={self.seed} node={self.node} level={self.level}"]
        for key in ("tick_ns", "end", "boot", "err0", "d_ms", "d_sm", "asymmetry"):
            out.append(f"K {key} {getattr(self, key)}")
        out.append(f"K own {self.own.hex()}")
        # At level 1 the node is told whom to follow; at level 2 the register reads zero.
        out.append(f"K master {(self.primary if self.level == 1 else bytes(10)).hex()}")
        out += [f"O {value}" for value in self.osc]
        out += [f"M {m.source.hex()} {m.start} {m.end} {m.off}" for m in self.masters]
        out += [f"R {e.t} {int(e.lost_resp)} {e.q_sm} {e.corr} {e.irq} {e.j3} {e.j4} {e.kind}" for e in self.exchanges]
        out += [f"F {f.arrival} {f.deliver} {f.jitter} {f.what} {f.data.hex()}" for f in self.frames]
        return "\n".join([*out, "END"]) + "\n"

    def write(self, path: str | Path) -> None:
        Path(path).write_text(self.text(), encoding="ascii")
