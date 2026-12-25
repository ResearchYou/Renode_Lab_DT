"""VaultFront.cs in Python, for a firmware that is called instead of emulated.

``Front`` holds the store, the script and the log exactly as the C# model does. ``run`` plays a plan
against any object with ``boot``, ``entry``, ``next_ms``, ``tick`` and at level 2 ``lid`` (the functions of vault.h) that reads
and writes registers through ``front.read`` and ``front.write``. Time stands still while the firmware
computes, except that ``front.work()`` (a count the firmware side supplies) stands for instructions.
"""

from __future__ import annotations

from typing import Callable, Protocol

from vault_plan import MS, SLOTS, Entry, Lid, Plan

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
    def lid(self, now_ms: int, is_open: int) -> None: ...


class Front:
    def __init__(self, plan: Plan, work: Callable[[], int]) -> None:
        self.plan, self.work = plan, work
        self.page = plan.page_words
        self.nv = [ERASED] * (plan.pages * self.page)
        self.pins = [int(plan.pins[s], 16) if s in plan.pins else ERASED for s in range(SLOTS)]
        self.log = [plan.start]
        self.t = 0  # us
        self.base = 0  # work() when the firmware was last called
        self.n = self.slot = self.addr = self.late = 0
        self.digits = [0] * 6
        self.cut = "-"
        self.cut_at: int | None = None
        self.read_seen = True
        self.read_work = 0
        self.off = False
        self.ops_left = self.cut_entry = 0
        self.turn_at = self.turn_count = -1
        self.new: list[int] = []
        self.page_cut = self.erased = self.lid_open = False

    def ns(self) -> int:
        return self.t * 1000 + round((self.work() - self.base) * NS_PER_INSTRUCTION)

    def write_log(self, kind: str, *words: object) -> None:
        self.log.append(" ".join(map(str, (kind, self.ns(), *words))))

    def cut_power(self, why: str) -> None:
        self.write_log("CUT", why)
        self.cut_entry = self.cut_entry or self.n
        self.off, self.cut_at = True, None

    def power(self) -> None:
        if self.late:
            self.write_log("LATE", self.late)
        self.write_log("POWER")
        self.off, self.late, self.cut, self.cut_at = False, 0, "-", None
        self.ops_left, self.turn_at, self.page_cut = 0, -1, False

    def types(self, e: Entry | Lid) -> bool:
        """Is this entry typed at all? See Entry.when."""
        return not (e.when == "fill" and self.cut_entry or e.when.startswith("after") and self.cut_entry != int(e.when[5:]))

    def enter(self, e: Entry) -> None:
        self.n, self.slot, self.digits = e.n, e.slot, [int(d) for d in e.digits]
        self.cut, self.read_seen = e.cut, False
        self.ops_left = int(e.cut[2:]) if e.cut.startswith("op") else 0
        self.new = [int(d) for d in e.new]
        self.erased = self.erased and self.page_cut
        self.page_cut = e.cut == "page"
        turn = e.cut.startswith("turn")
        if not turn:
            self.turn_at = -1
        elif self.turn_at < 0:
            self.turn_at, self.turn_count = int(e.cut[4:]), -1
        self.cut_at = None if e.cut in ("-", "page") or turn else self.t + CUT_WINDOW
        self.write_log("ENTRY", e.n, e.slot, e.digits, *([e.new] if e.new else []))

    def operation(self, erase: bool) -> bool:
        """Does the power go in the middle of this store operation?"""
        if self.turn_at >= 0 and (self.turn_count >= 0 or erase):
            self.turn_count += 1
            return self.turn_count == self.turn_at
        if self.ops_left == 0:
            return False
        self.ops_left -= 1
        return self.ops_left == 0

    def read(self, reg: int) -> int:
        if reg == 0x00:
            return 0x50564C54
        if reg == 0x08:
            return self.slot
        if reg == 0x0C:
            return int(bool(self.new))
        if 0x28 <= reg < 0x40:
            return self.new[(reg - 0x28) // 4] if self.new else 0
        if reg == 0x48:
            return int(self.lid_open)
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
            if self.cut == "result" or self.page_cut and self.erased:
                self.cut_power("result")
        elif reg == 0x44:
            self.write_log("BOLT", value & 1)
        elif reg == 0x50:
            self.addr = value
        elif reg == 0x54 and self.addr < len(self.nv):
            torn = self.operation(False)
            self.nv[self.addr] &= value | 0xFFFF0000 if torn else value
            self.write_log("NV", self.addr, f"{self.nv[self.addr]:08x}")
            if torn:
                self.cut_power("program")
        elif reg == 0x58 and value * self.page < len(self.nv):
            half = self.operation(True)
            self.erased = True
            for i in range(self.page // 2 if half else self.page):
                self.nv[value * self.page + i] = ERASED
            self.write_log("ERASE", value, int(half))
            if half:
                self.cut_power("erase")


def run(plan: Plan, firmware: Callable[[Front], Firmware], work: Callable[[], int]) -> list[str]:
    """The log of the plan. ``firmware(front)`` gives a firmware just after power-on, with fresh RAM."""
    front = Front(plan, work)
    events = sorted([(t, 0, name) for name, t in plan.phases] + [(e.t, 1, e) for e in plan.entries]
                    + [(t, 3, (lid, i)) for lid in plan.lids for i, t in enumerate(lid.moves())] + [(t, 4, None) for t in plan.pulls], key=lambda e: e[:2])
    events.append((plan.end, 2, None))
    fw, since, played = firmware(front), 0, False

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
            front.cut_entry = 0
            settle()
        elif kind == 1 and front.types(event):
            front.enter(event)
            now = (t - since) // MS
            call(fw.entry, now)
            if not front.off:
                call(fw.tick, now)
            settle()
        elif kind == 3:
            lid, i = event
            played = front.types(lid) if i == 0 else played
            if played:
                front.lid_open = not front.lid_open
                front.write_log("LID", int(front.lid_open))
                call(fw.lid, (t - since) // MS, int(front.lid_open))
                if not front.off:
                    call(fw.tick, (t - since) // MS)
                settle()
        elif kind == 4:
            front.cut_power("pull")
            settle()
        elif kind == 2:
            front.write_log("END")
    return front.log
