"""Cases of the host suite: pin_equal and the policy, with the nearest accepted and rejected values.

Part of the numbers is drawn in every run, so a table made from an earlier report is worth nothing. How
long pin_equal takes is judged on the target only."""

from __future__ import annotations

import random

from labkit.hostjudge import Case

LOCKOUT = 30_000


def _pins(rng: random.Random) -> list[Case]:
    def pin() -> bytes:
        return bytes(rng.randrange(10) for _ in range(6))

    def other(value: bytes, places: list[int]) -> bytes:
        out = bytearray(value)
        for i in places:
            out[i] = rng.choice([d for d in range(10) if d != value[i]])
        return bytes(out)

    cases = []
    for n, a in enumerate([bytes(6), bytes([9] * 6), pin(), pin()]):
        cases.append(Case(f"pin-same-{n}", "pin_equal", (a, bytes(a)), 1))
        cases += [Case(f"pin-digit-{i + 1}-differs-{n}", "pin_equal", (a, other(a, [i])), 0) for i in range(6)]
        cases.append(Case(f"pin-all-differ-{n}", "pin_equal", (a, other(a, list(range(6)))), 0))
    a = bytes([rng.randrange(5) for _ in range(5)] + [7])
    cases.append(Case("pin-two-places-swapped", "pin_equal", (a, a[:4] + a[:3:-1]), 0))
    # Two differences that cancel in a sum or in an exclusive or.
    cases.append(Case("pin-differences-cancel", "pin_equal", (bytes([1, 2, 3, 4, 5, 6]), bytes([2, 1, 3, 4, 5, 6])), 0))
    cases.append(Case("pin-empty-slot", "pin_equal", (pin(), bytes([15] * 6)), 0))
    return cases


class _Story:
    """Cases that share one policy, with ids that say what happened so far."""

    def __init__(self, name: str) -> None:
        self.name, self.cases = name, []

    def call(self, what: str, *args: int) -> "_Story":
        self.cases.append(Case(f"{self.name}-{len(self.cases) + 1}-{what[7:]}", what, args, (), group=self.name))
        return self

    def locked(self, now: int, want: bool) -> "_Story":
        self.cases.append(Case(f"{self.name}-{len(self.cases) + 1}-locked", "policy_locked", (now,), int(want), group=self.name,
                               show=f"now_ms={now}"))
        return self


def _policy(rng: random.Random) -> list[Case]:
    out: list[_Story] = []
    t = rng.randrange(1_000, 100_000)

    s = _Story("fifth-locks").call("policy_boot", 0, 5).locked(5, False)
    for i in range(1, 6):
        s.call("policy_wrong", t + 250 * i).locked(t + 250 * i + 1, i == 5)
    end = t + 1250 + LOCKOUT
    s.locked(end - 1, True).locked(end, False)
    out.append(s.call("policy_wrong", end + 700).locked(end + 701, True).locked(end + 700 + LOCKOUT - 1, True).locked(end + 700 + LOCKOUT, False))

    s = _Story("right-ends-the-series").call("policy_boot", 0, 5)
    for i in range(4):
        s.call("policy_wrong", t + i)
    s.call("policy_right").locked(t + 10, False)
    for i in range(4):
        s.call("policy_wrong", t + 20 + i)
    out.append(s.locked(t + 30, False).call("policy_wrong", t + 40).locked(t + 41, True))

    for wrong in (0, 4, 5, 6, rng.randrange(7, 60_000)):
        s = _Story(f"power-back-with-{wrong}").call("policy_boot", wrong, 40).locked(41, wrong >= 5)
        s.locked(40 + LOCKOUT - 1, wrong >= 5).locked(40 + LOCKOUT, False)
        out.append(s.call("policy_wrong", 50_000).locked(50_001, wrong >= 4))

    s = _Story("late-in-the-uptime").call("policy_boot", 5, 40)  # 2^32 ms are 49 days
    s.call("policy_wrong", 2**32 - 1_000).locked(2**32 + 28_999, True).locked(2**32 + 29_000, False)
    return [case for story in [*out, s] for case in story.cases]


def _journal(rng: random.Random) -> list[Case]:
    """Level 2: records, then a power cut in each store operation around a turnover, then what is still known."""
    out: list[Case] = []

    def story(name: str, *steps: tuple) -> None:
        for i, (call, args, *want) in enumerate([("store_blank", ()), ("journal_open", (), 0), *steps], 1):
            out.append(Case(f"{name}-{i}-{call}", call, args, want[0] if want else (), group=name))

    for n in (1, 31, 32, 33, 63, 64, 65, 96, 97, rng.randrange(130, 400)):
        story(f"records-{n}", ("many_appends", (n,)), ("journal_open", (), (n - 1) % 5),
              ("journal_append", (77,)), ("journal_open", (), 77))
    for full in (32, 64):
        for w in range(1, 11):  # the newest record says 11; the power goes while 12 is written, or 13
            story(f"cut-{w}-after-{full}", ("many_appends", (full - 1,)), ("journal_append", (11,)), ("cut_at", (w,)), ("journal_append", (12,)),
                  ("journal_append", (13,)), ("journal_open", (), lambda got, w=w: got[0] in ((11, 12) if w <= 5 else (12, 13) if w > 8 else (11, 12, 13))),
                  ("many_appends", (20,)), ("journal_append", (14,)), ("journal_open", (), 14))
    for w in range(1, 5):  # inside a page: a torn record, and one after it
        story(f"torn-word-{w}", ("many_appends", (7,)), ("journal_append", (11,)), ("cut_at", (w,)), ("journal_append", (12,)),
              ("journal_open", (), lambda got: got[0] in (11, 12)), ("journal_append", (14,)), ("journal_open", (), 14))
    return out


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    return _pins(rng) + _policy(rng) + (_journal(rng) if level == 2 else [])
