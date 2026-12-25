"""The witness's reads of a station, run in CPython with stand-ins for the .NET and Renode names it imports."""
import importlib
import sys
import types
import zlib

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


@pytest.fixture()
def witness(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    sha = types.SimpleNamespace(Create=lambda: None)
    for name, attributes in {"System": {}, "System.IO": {"StreamWriter": object}, "System.Security": {},
                             "System.Security.Cryptography": {"SHA256": sha}, "Antmicro": {}, "Antmicro.Renode": {},
                             "Antmicro.Renode.Peripherals": {}, "Antmicro.Renode.Peripherals.Bus": {}, "sp_cfg": {}}.items():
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
