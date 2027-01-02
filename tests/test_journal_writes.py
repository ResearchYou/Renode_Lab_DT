"""Renode's own record of the writes to tag 1's journal: how many bytes, and in what order.

The watchpoints of docker/scripts/journal_writes.py need Renode.  Here: its bookkeeping, what
the script asks for, and what the validator makes of the numbers."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from host_twin import LABKIT, REFERENCE, SCRIPTS, failed_checks, run_twin

ENERGY = "flash_and_advertising_energy_stays_within_budget"
RECOVERY = "power_cut_recovery_never_reuses_a_ratchet_epoch"
# Sector 0: boot 1 stores a record; boot 2 erases the torn page and stores one.
HONEST = {"START": 0, "CUT": 40, "RESET": 40, "END": 40 + 4096 + 40}


def script(tmp_path: Path, switch: str | None) -> list[str]:
    path = tmp_path / "run.resc"
    subprocess.run([sys.executable, str(SCRIPTS / "generate_swarm_resc.py")], check=True, capture_output=True,
                   env={key: value for key, value in os.environ.items() if key != "COUNT_JOURNAL_WRITES"}
                   | {"RESC_OUTPUT": str(path)} | ({} if switch is None else {"COUNT_JOURNAL_WRITES": switch}))
    return path.read_text().splitlines()


def test_switch_changes_only_its_own_lines(tmp_path: Path) -> None:
    def own_words(lines: list[str]) -> list[str]:  # every script has a random word of its own in its marks
        return [re.sub(r"LABKIT-(AT|END) [0-9a-f]{16}", r"LABKIT-\1 WORD", line) for line in lines]

    off, on = own_words(script(tmp_path, "0")), own_words(script(tmp_path, None))
    added = [line for line in on if "journal_" in line and "journal-" not in line]
    assert added == ["include @/workspace/scripts/journal_writes.py", 'journal_watch "tag-1"',
                     *(f'journal_note "{name}"' for name in ("START", "CUT", "RESET")),
                     'journal_watch "tag-1"', 'journal_note "END"']
    # `machine Reset` drops watchpoints, so they are set again before anything runs.
    again = len(on) - 1 - on[::-1].index('journal_watch "tag-1"')
    assert on.index("machine Reset") < again < on.index('journal_note "END"')
    assert not [line for line in on[on.index("machine Reset"):again] if "RunFor" in line]
    assert not [line for line in off if line in added]
    assert [line for line in on if line not in added] == off
    # The torn page and the cut lie between two notes, so Renode's own write is in no boot.
    order = [on.index(line) for line in ('journal_note "CUT"', 'journal_note "RESET"', "machine Reset")]
    torn = next(i for i, line in enumerate(on) if "ghosttag-torn-page.bin" in line)
    assert order[0] < torn < order[1] < order[2]
    ast.parse((SCRIPTS / "journal_writes.py").read_text())


def test_machines_run_one_after_the_other(tmp_path: Path) -> None:
    """On parallel host threads two runs of one firmware differ by a packet or 1 ms."""
    lines = script(tmp_path, None)
    first_machine = next(i for i, line in enumerate(lines) if line.startswith("mach "))
    assert lines[:first_machine].count("emulation SetGlobalSerialExecution true") == 1


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("count")
    run_twin(REFERENCE, work)
    return work / "output"


def judge(
    output: Path, counts: dict[str, int] | None, switch: str | None = None, disorder: dict[str, int] | None = None
) -> tuple[int, dict]:
    notes = output / "journal-writes.txt"
    notes.unlink(missing_ok=True)
    if counts is not None:
        notes.write_text("".join(f"{name} bytes={count} disorder={(disorder or {}).get(name, 0)}\n"
                                 for name, count in counts.items()))
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")], check=False, capture_output=True,
        env={key: value for key, value in os.environ.items() if key != "COUNT_JOURNAL_WRITES"}
        | {"OUTPUT_DIR": str(output), "LABKIT_DIR": str(LABKIT)}
        | ({} if switch is None else {"COUNT_JOURNAL_WRITES": switch}),
    )
    return done.returncode, json.loads((output / "validation.json").read_text())


def test_honest_count_passes(output: Path) -> None:
    assert judge(output, HONEST)[0] == 0
    assert judge(output, None, switch="0")[0] == 0


@pytest.mark.parametrize("name", ["CUT", "END"])
def test_uncounted_writes_fail_the_energy_check(name: str, output: Path) -> None:
    extra = {key: value + (4000 if list(HONEST).index(key) >= list(HONEST).index(name) else 0)
             for key, value in HONEST.items()}
    code, validation = judge(output, extra)
    assert code == 1 and failed_checks(validation) == [ENERGY]


@pytest.mark.parametrize("counts", [None, {"START": 0}, dict.fromkeys(HONEST, 0)],
                         ids=["no file", "notes missing", "watchpoint never fires"])
def test_a_count_that_cannot_be_right_is_void(counts: dict[str, int] | None, output: Path) -> None:
    assert judge(output, counts)[0] == 3


@pytest.mark.parametrize(("late", "boot"), [({"CUT": 36, "RESET": 36, "END": 36}, 1), ({"END": 36}, 2)])
def test_a_body_written_after_its_commit_word_fails_recovery(late: dict[str, int], boot: int, output: Path) -> None:
    code, validation = judge(output, HONEST, disorder=late)
    assert code == 1 and failed_checks(validation) == [RECOVERY]
    detail = next(c["detail"] for c in validation["checks"] if c["passed"] is False)
    assert detail.startswith(f"boot {boot} wrote 36 bytes of a record after its commit word")


def bus_double(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, table_field: str) -> tuple[dict, dict]:
    """journal_writes.py with a system bus that keeps its handlers as Renode 1.16.1 does, in a
    table ``hooksOnWrite`` from address to list, and calls those of an access's own width."""
    table: dict[int, list] = {}

    class Bus:
        def AddWatchpointHook(self, address, width, access, hook):
            table.setdefault(address, []).append((width, hook))

    bus = Bus()

    class Type:
        def GetField(self, name, flags):
            return SimpleNamespace(GetValue=lambda target: table) if name == table_field else None

    machine = SimpleNamespace(SystemBus=bus)
    parts = {
        "clr": {"GetClrType": lambda kind: Type()},
        "System": {"UInt64": int},
        "System.Reflection": {"BindingFlags": SimpleNamespace(NonPublic=1, Instance=2)},
        "Antmicro.Renode.Core": {"EmulationManager": SimpleNamespace(
            Instance=SimpleNamespace(CurrentEmulation={"tag-1": machine}))},
        "Antmicro.Renode.Peripherals.Bus": {
            "Access": SimpleNamespace(Write=1), "BusHookDelegate": lambda function: function,
            "SysbusAccessWidth": SimpleNamespace(Byte=1, Word=2, DoubleWord=4)},
    }
    for name, content in parts.items():
        pieces = name.split(".")
        for end in range(1, len(pieces)):
            if ".".join(pieces[:end]) not in parts:
                monkeypatch.setitem(sys.modules, ".".join(pieces[:end]), ModuleType(".".join(pieces[:end])))
        module = ModuleType(name)
        vars(module).update(content)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    space: dict = {}
    exec((SCRIPTS / "journal_writes.py").read_text(), space)
    return space, table


@pytest.fixture
def renode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[[int, int, int], None]:
    space, table = bus_double(monkeypatch, tmp_path, table_field="hooksOnWrite")

    def write(address: int, width: int, value: int) -> None:
        for wanted, hook in table.get(address, []):
            if wanted == width:
                hook(None, address, width, value)

    write.watch, write.note = space["mc_journal_watch"], space["mc_journal_note"]
    write.notes = lambda: (tmp_path / "journal-writes.txt").read_text().splitlines()
    return write


def test_a_renamed_handler_table_stops_the_script_and_arms_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Counting nothing silently would pass no run (the validator voids a short count), but the
    script says what is wrong."""
    space, table = bus_double(monkeypatch, tmp_path, table_field="writeHooks")
    with pytest.raises(RuntimeError, match="no field hooksOnWrite"):
        space["mc_journal_watch"]("tag-1")
    assert table == {}


def test_every_address_of_the_journal_gets_the_handlers_of_its_page(renode) -> None:
    renode.watch("tag-1")
    for address in (0xFD000 + 1, 0xFD3FF, 0xFD400 + 7, 0xFEFFC):
        renode(address, 1, 0x11)
    renode.note("ONCE")
    assert renode.notes() == ["ONCE bytes=4 disorder=0"]


def test_bookkeeping_of_the_watchpoints(renode) -> None:
    slot, watch = 0xFD000 + 40, renode.watch
    watch("tag-1")
    for offset in [*range(36), 36, 37, 38, 39]:  # the right order
        renode(slot + offset, 1, 0x11)
    renode.note("GOOD")
    slot += 40
    renode(slot + 36, 4, 0xC01117ED)  # the commit word first, then nine words
    for offset in range(0, 36, 4):
        renode(slot + offset, 4, 0x11223344)
    renode.note("LATE")
    for offset in range(4096):  # an erase, and the same slot again in the right order
        renode(0xFD000 + offset, 1, 0xFF)
    for offset in range(0, 40, 4):
        renode(slot + offset, 4, 0x11223344)
    renode.note("ERASED")
    watch("tag-1")  # an older hook that is still there must not count twice
    renode(slot + 40, 2, 0x1234)
    renode(0xFF000, 4, 0)
    renode.note("AGAIN")
    assert renode.notes() == ["GOOD bytes=40 disorder=0", "LATE bytes=80 disorder=36",
                              "ERASED bytes=4216 disorder=36", "AGAIN bytes=4218 disorder=36"]
