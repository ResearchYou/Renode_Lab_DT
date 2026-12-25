"""VaultFront.cs in Python, for a firmware that is called instead of emulated.

``Front`` holds the store, the script and the log exactly as the C# model does. ``run`` plays a plan
against any object with ``boot``, ``entry``, ``next_ms``, ``tick`` (the functions of vault.h) that reads
and writes registers through ``front.read`` and ``front.write``. Time stands still while the firmware
computes, except that ``front.work()`` (a count the firmware side supplies) stands for instructions.
"""

from __future__ import annotations

from typing import Callable, Protocol

from vault_plan import JOURNAL_RECORDS, MS, SLOTS, Plan

ERASED = 0xFFFFFFFF
NS_PER_INSTRUCTION = 1000 / 64
CUT_WINDOW = 900 * MS
BOOT = 1 * MS  # from the reset to lock_boot, about
NEVER = 2**63 - 1


class Firmware(Protocol):
    def boot(self, now_ms: int) -> None: ...
    def entry(self, now_ms: int) -> None: ...
    def next_ms(self) -> int: ...
    def tick(self, now_ms: int) -> None: ...


class Front:
    def __init__(self, plan: Plan, work: Callable[[], int]) -> None:
        self.plan, self.work = plan, work
        self.nv = [ERASED] * (4 * JOURNAL_RECORDS)
        self.pins = [int(plan.pins[s], 16) if s in plan.pins else ERASED for s in range(SLOTS)]
        self.log = [f"START {len(plan.entries) + len(plan.phases) + 1}"]
        self.t = 0  # us
        self.base = 0  # work() when the firmware was last called
        self.n = self.slot = self.addr = self.late = 0
        self.digits = [0] * 6
        self.cut = "-"
        self.cut_at: int | None = None
        self.read_seen = True
        self.read_work = 0
        self.off = False

    def ns(self) -> int:
        return self.t * 1000 + round((self.work() - self.base) * NS_PER_INSTRUCTION)

    def write_log(self, kind: str, *words: object) -> None:
        self.log.append(" ".join(map(str, (kind, self.ns(), *words))))

    def cut_power(self, why: str) -> None:
        self.write_log("CUT", why)
        self.off, self.cut_at = True, None

    def power(self) -> None:
        if self.late:
            self.write_log("LATE", self.late)
        self.write_log("POWER")
        self.off, self.late, self.cut, self.cut_at = False, 0, "-", None

    def read(self, reg: int) -> int:
        if reg == 0x00:
            return 0x50564C54
        if reg == 0x08:
            return self.slot
        if 0x10 <= reg < 0x28:
            if not self.read_seen and not self.off:
                self.read_seen, self.read_work = True, self.work()
            return self.digits[(reg - 0x10) // 4]
        if reg == 0x5C:
            return self.nv[self.addr] if self.addr < len(self.nv) else ERASED
        if 0x80 <= reg < 0xC0:
            return self.pins[(reg - 0x80) // 4]
        return 0

    def write(self, reg: int, value: int) -> None:
        if self.off:
            self.late += 1
        elif reg == 0x40:
            done = self.work() - self.read_work
            self.write_log("RESULT", self.n, value, *((done, round(done * NS_PER_INSTRUCTION)) if self.read_seen else (-1, -1)))
            if self.cut == "result":
                self.cut_power("result")
        elif reg == 0x44:
            self.write_log("BOLT", value & 1)
        elif reg == 0x50:
            self.addr = value
        elif reg == 0x54 and self.addr < len(self.nv):
            self.nv[self.addr] &= value
            self.write_log("NV", self.addr, f"{self.nv[self.addr]:08x}")


def run(plan: Plan, firmware: Callable[[Front], Firmware], work: Callable[[], int]) -> list[str]:
    """The log of the plan. ``firmware(front)`` gives a firmware just after power-on, with fresh RAM."""
    front = Front(plan, work)
    events = sorted([(t, 0, name) for name, t in plan.phases] + [(e.t, 1, e) for e in plan.entries], key=lambda e: e[:2])
    events.append((plan.end, 2, None))
    fw, since = firmware(front), 0

    def call(what: Callable[..., None], *args: int) -> None:
        front.base = work()
        what(*args)

    def start() -> None:
        nonlocal fw, since
        while True:
            fw, since = firmware(front), front.t
            call(fw.boot, BOOT // MS)
            if not front.off:
                return
            front.power()

    def settle() -> None:
        """After a call into the firmware: the machine resets if the power was cut."""
        if front.off:
            front.power()
            start()

    def advance(until: int) -> None:
        """Ticks the firmware asked for, and the end of a cut's window, up to ``until``."""
        spins = 0
        while True:
            due = fw.next_ms()
            tick = NEVER if due == NEVER else max(since + due * MS, front.t)
            cut = front.cut_at if front.cut_at is not None else NEVER
            if min(tick, cut) > until or spins > 1000:  # a firmware that asks for the past would spin here
                front.t = until
                return
            spins = spins + 1 if min(tick, cut) == front.t else 0
            front.t = min(tick, cut)
            front.base = work()
            if cut <= tick:
                front.cut_power("window")
            else:
                call(fw.tick, (front.t - since) // MS)
            settle()

    start()
    for t, kind, event in events:
        advance(t)
        front.t, front.base = t, work()
        if kind == 0:
            front.nv = [ERASED] * len(front.nv)
            front.write_log("FRESH", event)
            front.cut_power("fresh")
            settle()
        elif kind == 1:
            front.n, front.slot, front.digits = event.n, event.slot, [int(d) for d in event.digits]
            front.cut, front.read_seen = event.cut, False
            front.cut_at = None if event.cut == "-" else t + CUT_WINDOW
            front.write_log("ENTRY", event.n, event.slot, event.digits)
            now = (t - since) // MS
            call(fw.entry, now)
            if not front.off:
                call(fw.tick, now)
            settle()
        else:
            front.write_log("END")
    return front.log
