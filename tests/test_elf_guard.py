from __future__ import annotations

import struct

import elf_guard
import pytest


def elf(*segments: tuple[int, int, int], machine: int = 40) -> bytes:
    head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack(
        "<HHIIIIIHHHHHH", 2, machine, 1, 0x08000001, 52, 0, 0, 52, 32, len(segments), 0, 0, 0)
    return head + b"".join(struct.pack("<8I", 1, 0, paddr, paddr, filesz, memsz, 5, 4)
                           for paddr, filesz, memsz in segments)


CODE, BSS = (0x08000000, 0xE20, 0xE20), (0x20000000, 0, 300)


def test_the_normal_layout_is_accepted():
    assert elf_guard.problem(elf(CODE, BSS)) is None
    assert elf_guard.problem(elf((0x08000000, 0x4000, 0x4000), BSS)) is None


@pytest.mark.parametrize("segment", [
    (0x08004000, 308, 308),          # a ready-made record
    (0x08000000, 0x4001, 0x4001),    # code one byte into sector 1
    (0x08001000, 0, 0x3A30),         # .bss with a flash load address: wipes sector 1
    (0x50000204, 4, 4),              # the mock host's registers
    (0x40023C10, 4, 4),              # FLASH_CR
])
def test_anything_else_is_refused(segment):
    assert "may only use" in elf_guard.problem(elf(CODE, segment))


def test_other_files_are_refused():
    assert elf_guard.problem(b"") and elf_guard.problem(b"MZ" * 100)
    assert "ARM" in elf_guard.problem(elf(CODE, machine=62))
    assert "headers" in elf_guard.problem(elf())


def test_level_4_also_keeps_sector_2_free():
    record = (0x08008000, 308, 308)
    assert elf_guard.problem(elf(CODE, record)) is None
    assert "sectors 1 and 2" in elf_guard.problem(elf(CODE, record), 4)
    assert elf_guard.problem(elf(CODE, BSS), 4) is None
