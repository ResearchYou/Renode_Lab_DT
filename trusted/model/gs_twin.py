#!/usr/bin/env python3
"""GridClock.cs in Python: the same plan and the same firmware actions give the same two logs.

Two uses. The validator replays the actions a run logged (`replay`) and compares: a difference means
that the simulator, not the firmware, is wrong, and the run is void. The tests put the C firmware
itself on top (tests/host_twin) to predict a run without Renode.

Order inside one tick k, which ends at true time k * tick_ns: the clock advances with the rate it had,
frames that arrived in the tick get their stamps, the crystal takes its next value, every tenth
tick writes a truth line, frames that are due go to the receive queue, then the firmware runs. What the
firmware writes counts from the end of tick k.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Callable, Iterable

from gs_plan import DELAY_REQ, DT, PORT_OFF, UPPB, Plan, delay_resp

FRAC = 10**15                       # one ns in units of uppb x ns
TRUTH_EVERY = 10                    # ticks
HEARTBEAT = 100                     # ticks: an interrupt even when nothing arrives
MAX_PPB = 200_000
MAX_STEP = 10**13                   # ns; keeps 64 bits enough for any sequence of steps
TRUTH_HEADER = "t_ns,err_ns,osc_uppb,adj_ppb,steps,quality"


class Received:
    __slots__ = ("arrival", "jitter", "data", "what", "stamp")

    def __init__(self, arrival: int, jitter: int, data: bytes, what: str) -> None:
        self.arrival, self.jitter, self.data, self.what, self.stamp = arrival, jitter, data, what, 0


class GridClock:
    def __init__(self, plan: Plan) -> None:
        self.plan, self.P = plan, plan.tick_ns
        self.k = self.seg = self.steps = self.quality = self.adj = 0
        self.err, self.frac, self.osc = plan.err0, 0, plan.osc[0]
        self.queue: deque[Received] = deque()
        self.t3 = 0
        self.last_t4: int | None = None
        self.truth: list[str] = [TRUTH_HEADER]
        self.events: list[str] = []
        self.arrivals: dict[int, list[Received]] = defaultdict(list)
        self.deliveries: dict[int, list[Received]] = defaultdict(list)
        for f in plan.frames:
            self._schedule(Received(f.arrival, f.jitter, f.data, f.what), f.deliver)
        self.ticks = plan.end // self.P

    # --- the model ---------------------------------------------------------------------------

    def _schedule(self, frame: Received, deliver: int) -> None:
        tick = frame.arrival // self.P + 1          # the tick in which it arrives
        self.arrivals[tick].append(frame)
        self.deliveries[max(tick, -(-deliver // self.P), self.k + 1)].append(frame)

    def _advance(self, ticks: int) -> None:
        self.frac += (self.osc + self.adj * UPPB) * self.P * ticks
        self.err += self.frac // FRAC
        self.frac %= FRAC
        self.k += ticks

    def _tick(self) -> bool:
        """Finish the next tick; True when the interrupt line goes up."""
        arrived = self.arrivals.pop(self.k + 1, None)
        if arrived:
            start, rate = self.k * self.P, self.osc + self.adj * UPPB
            for f in arrived:
                f.stamp = (self.plan.boot + f.arrival + self.err
                           + (self.frac + rate * (f.arrival - start)) // FRAC + f.jitter)
        self._advance(1)
        self._crystal()
        if self.k % TRUTH_EVERY == 0:
            self.truth.append(f"{self.k * self.P},{self.err},{self.osc},{self.adj},{self.steps},{self.quality}")
        due = self.deliveries.pop(self.k, None)
        for f in due or ():
            self.queue.append(f)
            self.events.append(f"RX {self.k} {f.what} {f.stamp} {f.data.hex()}")
        return bool(due) or self.k % HEARTBEAT == 0

    def _crystal(self) -> None:
        while (self.seg + 1) * DT <= self.k * self.P:
            self.seg += 1
            self.osc = self.plan.osc[self.seg]

    def run(self, firmware: Callable[[int], None], also: Iterable[int] = ()) -> "GridClock":
        """`firmware(k)` runs at start, at every interrupt and at the ticks of `also`."""
        extra = set(also)
        firmware(0)
        while self.k < self.ticks:
            # Skip ticks in which nothing can happen; the sum is the same.
            quiet = 0
            boundary = -(-(self.seg + 1) * DT // self.P)
            while True:
                k = self.k + quiet + 1
                if (k >= self.ticks or k >= boundary or k % TRUTH_EVERY == 0 or k in self.arrivals
                        or k in self.deliveries or k in extra):
                    break
                quiet += 1
            if quiet:
                self._advance(quiet)
            if (self._tick() or self.k in extra) and self.k < self.ticks:
                firmware(self.k)
        self.truth.append(f"END {self.k}")
        self.events.append(f"END {self.k}")
        return self

    # --- the registers -------------------------------------------------------------------------

    def now(self) -> int:
        return self.plan.boot + self.k * self.P + self.err

    def rx(self) -> Received | None:
        return self.queue.popleft() if self.queue else None

    def set_adj(self, ppb: int) -> None:
        ppb = max(-MAX_PPB, min(MAX_PPB, ppb))
        if ppb != self.adj:
            self.adj = ppb
            self.events.append(f"ADJ {self.k} {ppb}")

    def step(self, delta: int) -> None:
        delta = max(-MAX_STEP, min(MAX_STEP, delta))
        self.err += delta
        self.steps += 1
        self.events.append(f"STEP {self.k} {delta}")

    def set_quality(self, value: int) -> None:
        value &= 0xFF
        if value != self.quality:
            self.quality = value
            self.events.append(f"QUAL {self.k} {value}")

    def reset(self, _value: Any = None) -> None:
        """The node reset itself: its clock and its messages do not care."""
        self.events.append(f"RESET {self.k}")

    def tx(self, data: bytes) -> int:
        plan, t = self.plan, self.k * self.P
        index = min(max((t - plan.sync_phase) // DT, 0), len(plan.exchanges) - 1)
        e = plan.exchanges[index]
        self.t3 = self.now() + e.j3
        self.events.append(f"TX {self.k} {self.t3} {data.hex()}")
        if len(data) < 54 or data[0] & 0x0F != DELAY_REQ or data[1] & 0x0F != 2 or data[4] != 0:
            return self.t3
        target = data[44:54]
        master = next((m for m in plan.masters if m.source == target and m.start <= t < m.end), None)
        if master is None:
            return self.t3
        seq = int.from_bytes(data[30:32], "big")
        there = t + plan.d_sm + e.corr // 65536 + e.q_sm
        t4 = plan.boot + there + master.off + e.j4
        arrival = there + plan.d_ms
        me = data[20:30]
        if e.kind == "resp-port":
            other = me[:8] + ((int.from_bytes(me[8:], "big") + 1) & 0xFFFF).to_bytes(2, "big")
            self._schedule(Received(arrival, 0, delay_resp(target, other, seq, t4 + PORT_OFF, e.corr), "other-port"),
                           arrival + e.irq)
        elif e.kind == "resp-seq" and self.last_t4 is not None:
            self._schedule(Received(arrival, 0, delay_resp(target, me, seq - 1, self.last_t4, e.corr), "old-answer"),
                           arrival + e.irq)
        self.last_t4 = t4
        if not e.lost_resp:
            self._schedule(Received(arrival, 0, delay_resp(target, me, seq, t4, e.corr), "answer"), arrival + e.irq)
        return self.t3


def actions(events: Iterable[str]) -> dict[int, list[tuple[str, Any]]]:
    """What the firmware did, by tick: the ADJ, STEP, QUAL, RESET and TX lines of an event log."""
    out: dict[int, list[tuple[str, Any]]] = defaultdict(list)
    for line in events:
        word, k, *rest = line.split(" ")
        if word in ("ADJ", "STEP", "QUAL"):
            out[int(k)].append((word, int(rest[0])))
        elif word == "RESET":
            out[int(k)].append((word, None))
        elif word == "TX":
            out[int(k)].append((word, bytes.fromhex(rest[1])))
    return out


def replay(plan: Plan, events: Iterable[str]) -> GridClock:
    """The logs the model must have written if the firmware did exactly what `events` says."""
    clock, todo = GridClock(plan), actions(events)
    do = {"ADJ": clock.set_adj, "STEP": clock.step, "QUAL": clock.set_quality, "TX": clock.tx,
          "RESET": clock.reset}

    def firmware(k: int) -> None:
        for word, value in todo.get(k, ()):
            do[word](value)

    return clock.run(firmware, also=todo)
