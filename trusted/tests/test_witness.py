"""The witness, run in CPython with stand-ins for the .NET and Renode names it imports."""
import importlib
import sys
import types
import zlib
from collections.abc import Callable

import pytest

SLOT_A = 0x08020000


class Bus:
    """A station's memory. ReadBytes pauses the machine it reads; the witness's calls come from another one."""

    def __init__(self) -> None:
        self.words: dict[int, int] = {}

    def ReadDoubleWord(self, address: int) -> int:
        return self.words.get(address, 0xFFFFFFFF)

    def ReadBytes(self, address: int, size: int) -> bytes:
        raise AssertionError("ReadBytes on another machine, from the gateway's hook")


class Clock:
    """Renode's master time source: a list of actions, each done when every machine has reached its time."""
    Domain = "master"

    def __init__(self) -> None:
        self.now = 0
        self.waiting: list[tuple[int, Callable[[object], None]]] = []

    def ExecuteInSyncedState(self, action: Callable[[object], None], stamp: tuple[int, str]) -> None:
        assert stamp[1] == self.Domain and stamp[0] >= self.now
        self.waiting.append((stamp[0], action))

    def run_to(self, now: int) -> None:
        for when, action in sorted(self.waiting, key=lambda item: item[0]):
            if when <= now:
                self.now = when
                self.waiting.remove((when, action))
                action(None)
        self.now = now


class Machine(dict):  # type: ignore[type-arg]
    def __init__(self, clock: Clock) -> None:
        super().__init__({"sysbus": Bus(), "sysbus.cpu": types.SimpleNamespace(IsHalted=False)})
        self.clock = clock

    @property
    def ElapsedVirtualTime(self) -> types.SimpleNamespace:
        return types.SimpleNamespace(TimeElapsed=types.SimpleNamespace(TotalSeconds=self.clock.now / 1e6))


@pytest.fixture()
def clock() -> Clock:
    return Clock()


@pytest.fixture()
def witness(monkeypatch: pytest.MonkeyPatch, clock: Clock) -> types.ModuleType:
    sha = types.SimpleNamespace(Create=lambda: None)
    emulation = types.SimpleNamespace(CurrentEmulation=types.SimpleNamespace(MasterTimeSource=clock))
    for name, attributes in {"System": {"UInt64": int}, "System.IO": {"StreamWriter": object}, "System.Security": {},
                             "System.Security.Cryptography": {"SHA256": sha}, "Antmicro": {}, "Antmicro.Renode": {},
                             "Antmicro.Renode.Peripherals": {}, "Antmicro.Renode.Peripherals.Bus": {},
                             "Antmicro.Renode.Core": {"EmulationManager": types.SimpleNamespace(Instance=emulation)},
                             "Antmicro.Renode.Time": {"TimeInterval": types.SimpleNamespace(FromMicroseconds=int),
                                                      "TimeStamp": lambda interval, domain: (interval, domain)},
                             "sp_cfg": {"A": 1, "B": 2, "C": 3, "V2": 20, "MINUS_ONE": 40, "WIRE_SLOT": {}, "CUT_A_PCT": 50, "IMAGE_SIZE": 32768,
                                        "CUT_B_US": 312000, "CUT_C_US": 7000, "TOTAL_US": 135000000}}.items():
        module = types.ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(sys.modules[parent], child, module)
    monkeypatch.delitem(sys.modules, "sp_witness", raising=False)
    return importlib.import_module("sp_witness")


def record(generation: int, active: int, counter: int, progress: int) -> list[int]:
    data = b"".join(v.to_bytes(4, "little") for v in (0x53504A31, generation))
    data += bytes((active, 255, 0, 0)) + counter.to_bytes(4, "little") + bytes((53, 0, 0, 0)) + progress.to_bytes(4, "little")
    data += zlib.crc32(data).to_bytes(4, "little") + bytes(4)
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, 32, 4)]


def test_the_journal_and_a_blank_slot_are_read_word_by_word(witness: types.ModuleType) -> None:
    bus = Bus()
    witness.MACHINES[1] = {"sysbus": bus}
    assert witness.journal(1) == "active=0 pending=255 trial=0 attempts=0 counter=1 jid=0 jprogress=0"
    for at, fields in ((0, (1, 0, 1, 512)), (32, (2, 1, 2, 4096))):
        bus.words.update({witness.JOURNAL + at + 4 * i: w for i, w in enumerate(record(*fields))})
    assert witness.journal(1) == "active=1 pending=255 trial=0 attempts=0 counter=2 jid=53 jprogress=4096"
    assert witness.blank(1, 0)
    bus.words[SLOT_A + 0x20000 - 4] = 0
    assert not witness.blank(1, 0)


@pytest.fixture()
def winter(witness: types.ModuleType, clock: Clock, monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Five machines, the log as a list of lines, the monitor's commands, and one line of the gateway at a time."""
    log: list[str] = []
    said: list[str] = []
    dumps: list[int] = []
    machines = [Machine(clock) for _ in range(5)]
    witness.MACHINES.update({st: machines[st - 1] for st in (1, 2, 3)})
    witness.EVERYONE.extend(machines)
    monkeypatch.setattr(witness, "DRV", types.SimpleNamespace(WriteLine=log.append))
    monkeypatch.setattr(witness, "MON", types.SimpleNamespace(Parse=said.append))
    monkeypatch.setattr(witness, "dump", lambda path: dumps.append(clock.now))

    def gateway(now: int, line: str) -> None:
        clock.run_to(now)
        witness.gateway_line(f"GW t={now} rx {line}")

    return types.SimpleNamespace(log=log, said=said, dumps=dumps, machines=machines, gateway=gateway)


def lines(winter: types.SimpleNamespace, kind: str) -> list[str]:
    return [line for line in winter.log if f" {kind} " in line]


def test_the_two_timed_cuts_come_once_at_their_moment(winter: types.SimpleNamespace, clock: Clock) -> None:
    winter.gateway(1_000_000, "RESULT st=3 id=20 code=0")
    winter.gateway(1_003_000, "RESULT st=3 id=20 code=0")  # sent twice
    winter.gateway(2_000_000, "HELLO st=2 ver=2 slot=1")
    winter.gateway(2_100_000, "HELLO st=2 ver=2 slot=1")
    assert winter.said == ['mach set "n2"', "machine Reset"]
    clock.run_to(9_000_000)
    assert lines(winter, "CUT") == ["DRV t=1007000 CUT st=3 reason=commit", "DRV t=2312000 CUT st=2 reason=trial"]
    assert winter.said == ['mach set "n2"', "machine Reset", 'mach set "n1"', "machine Reset"]


def test_the_winter_ends_once_after_the_last_evidence_and_every_processor_stops(winter: types.SimpleNamespace, witness: types.ModuleType,
                                                                              clock: Clock) -> None:
    for st in (1, 2, 3):
        winter.gateway(st * 1_000_000, f"RESULT st={st} id=40 code=2")
    winter.gateway(5_000_000, "HELLO st=2 ver=2 slot=0")
    assert not clock.waiting
    winter.gateway(6_000_000, "HELLO st=2 ver=2 slot=1")
    winter.gateway(6_100_000, "HELLO st=2 ver=2 slot=1")
    assert not winter.dumps
    clock.run_to(135_000_000)
    witness.finish()
    assert lines(winter, "END") == ["DRV t=6300000 END reason=evidence"]
    assert winter.dumps == [6_300_000]
    assert all(machine["sysbus.cpu"].IsHalted for machine in winter.machines)
    assert winter.said == ['emulation SetGlobalQuantum "0.1"']  # B's trial cut was due 12 ms after the end


def test_a_winter_without_its_evidence_ends_with_the_plan(winter: types.SimpleNamespace, witness: types.ModuleType, clock: Clock) -> None:
    winter.gateway(1_000_000, "RESULT st=1 id=40 code=2")
    clock.run_to(135_000_000)
    witness.finish()
    assert lines(winter, "END") == ["DRV t=135000000 END reason=time"]
    assert winter.dumps == [135_000_000]
