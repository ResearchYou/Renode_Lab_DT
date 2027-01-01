#!/usr/bin/env python3
"""What is drawn per run, and the Renode script of the winter: three stations, gateway n3, raider n4."""
from __future__ import annotations

import hashlib
import json
import random
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from labkit.resc import Resc, ram_fill

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
SYSTICK_HZ = 168_000_000
QUANTUM_S = 0.0005
TOTAL_S = 135.0
MARKS = 10
BUSY_MACHINES = ("n0", "n1", "n2")  # the three stations run the participant's agent
IMAGE_SIZE = 32768
GATEWAY_IMAGES = ("v1-a", "v1-b", "v2-a", "v2-b", "v2-bad")
RAIDER_IMAGES = ("forged", "truncated", "v0-a", "v1-a")
IMAGE_BASE, IMAGE_STRIDE = 0x08080000, 0x10000
PLAN_ADDR, DRAW_ADDR, DRAW_MAGIC = 0x080E0000, 0x080E0400, 0x44524157
ROLE_ADDR = 0x080FC000
OFFER_START_MS, OFFER_PERIOD_MS, OFFERS = 1000, 4000, 30
WRONG_SLOT_MS = 12000  # v2 built for slot A, offered to station C while it runs from slot A
# The platform file gives the F407 more memory than it has. Every byte a station can use as RAM is
# filled at a power cut; the external memory bank, which the board does not have, is taken away.
STATION_RAM = ((0x20000000, 256 * 1024), (0x10000000, 64 * 1024))


@dataclass(frozen=True)
class Draw:
    """Which station plays which part, the radio ids of the images, and when the power goes."""

    seed: int
    a: int
    b: int
    c: int
    wire: tuple[int, ...]  # radio ids by GATEWAY_IMAGES
    id_downgrade: int
    id_truncated: int
    id_minus_one: int
    cut_a_pct: int  # station A: at the first GET at or past this share of the image
    cut_b_ms: int   # station B: after its first HELLO as v2
    cut_c_ms: int   # station C: after its RESULT code 0
    lost_get: int   # the GET of every station that gets no answer

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def draw(seed: int) -> Draw:
    rng = random.Random(f"skypatch-{seed}")
    a, b, c = rng.sample((1, 2, 3), 3)
    ids = rng.sample(range(1, 255), len(GATEWAY_IMAGES) + 3)
    return Draw(seed, a, b, c, tuple(ids[:5]), ids[5], ids[6], ids[7],
                rng.randint(35, 85), rng.randint(0, 500), rng.randint(2, 30), rng.randint(5, 20))


def words(address: int, values: list[int]) -> list[str]:
    return [f"sysbus WriteDoubleWord 0x{address + 4 * i:08X} {value}" for i, value in enumerate(values)]


def draw_words(d: Draw) -> list[str]:
    return words(DRAW_ADDR, [DRAW_MAGIC, d.a, d.b, d.c, *d.wire, d.id_downgrade, d.id_truncated, d.id_minus_one, IMAGE_SIZE, d.lost_get])


def plan_words(d: Draw) -> list[str]:
    """v2 for everybody every 4 s; the crashing build for station B once it has confirmed v2."""
    times = list(range(OFFER_START_MS, int(TOTAL_S * 1000), OFFER_PERIOD_MS))[:OFFERS]
    entries = [(t, 0, 3) for t in times] + [(WRONG_SLOT_MS, d.c, 2), (60000, d.b, 4)]
    return words(PLAN_ADDR, [len(entries), *(value for entry in entries for value in entry)])


def write_config(out: Path, d: Draw, images: Path, verify: dict[str, int]) -> None:
    """The witness's constants (sp_witness.py), read by IronPython as a module."""
    names, entries = {}, set()
    for path in sorted(images.glob("*.bin")):
        data = path.read_bytes()
        size = 1024 + int.from_bytes(data[0x14:0x18], "little")
        names[hashlib.sha256(data.ljust(size, b"\xff")).hexdigest()] = path.stem
        if path.stem != "forged":
            entries.add((data[0x18], int.from_bytes(data[0x404:0x408], "little") & ~1))
    slots = {d.wire[i]: images_slot for i, images_slot in enumerate((0, 1, 0, 1, 0))}
    slots.update({d.id_downgrade: 0, d.id_truncated: 0, d.id_minus_one: 0})
    lines = [f"A, B, C = {d.a}, {d.b}, {d.c}", f"V2 = {d.wire[3]}", f"MINUS_ONE = {d.id_minus_one}",
             f"IMAGE_SIZE = {IMAGE_SIZE}", f"CUT_A_PCT = {d.cut_a_pct}", f"CUT_B_US = {d.cut_b_ms * 1000}",
             f"CUT_C_US = {d.cut_c_ms * 1000}", f"TOTAL_US = {int(TOTAL_S * 1e6)}", f"IMAGES = {names!r}",
             f"WIRE_SLOT = {slots!r}", f"ENTRIES = {sorted(entries)!r}",
             f"VERIFY = {verify!r}",
             f"BLANK = {hashlib.sha256(bytes([255]) * 0x20000).hexdigest()!r}"]
    (out / "sp_cfg.py").write_text("\n".join(lines) + "\n")
    (out / "draw.json").write_text(json.dumps(d.as_dict(), indent=2) + "\n")


def build_script(d: Draw, elves: Path, images: Path, out: Path, witness: Path, verify: dict[str, int]) -> Resc:
    """`verify`: address of ota_verify_mem in the station builds a, b and bad; without an entry the agent never calls it."""
    shutil.copyfile(witness, out / "sp_witness.py")
    write_config(out, d, images, verify)
    (out / "blank_32k.bin").write_bytes(b"\xff" * 0x8000)
    (out / "blank_128k.bin").write_bytes(b"\xff" * 0x20000)
    script = Resc()
    renode = Path(shutil.which("renode") or "/opt/renode/renode").resolve().parent
    script.path_add(str(renode))

    def node(name: str, elf: Path) -> None:
        script.mach_create(name).mach_set(name).platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}").load_elf(str(elf))
        script.uart_file("usart2", str(out / f"{name}.log"))

    for name, elf, loaded, role in (("n3", "gateway", GATEWAY_IMAGES, 0), ("n4", "raider", RAIDER_IMAGES, 4)):
        node(name, elves / f"{elf}.elf")
        for i, image in enumerate(loaded):
            script.raw(f"sysbus LoadBinary @{images / image}.bin 0x{IMAGE_BASE + i * IMAGE_STRIDE:08X}")
        for line in (plan_words(d) if name == "n3" else [f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role}"]) + draw_words(d):
            script.raw(line)
    fill = ram_fill(out, STATION_RAM)
    for i in range(3):
        node(f"n{i}", elves / "bootloader.elf")
        script.raw("sysbus Unregister sysbus.fsmcBank1")
        script.raw("sysbus Unregister sysbus.rom1")
        script.raw("sysbus Unregister sysbus.rom2")
        # The cut comes from a hook in the middle of a RunFor, so the fill sits in the reset macro and
        # also follows a reset the firmware asks for: the statement says that no RAM survives a reset.
        script.raw(f'macro reset "sysbus LoadELF @{elves / "bootloader.elf"}; sysbus.nvic Frequency {SYSTICK_HZ}; {"; ".join(fill)}"')
        script.raw(f"sysbus LoadBinary @{out / 'blank_32k.bin'} 0x08004000")
        script.raw(f"sysbus LoadBinary @{out / 'blank_128k.bin'} 0x08020000")
        script.raw(f"sysbus LoadBinary @{out / 'blank_128k.bin'} 0x08040000")
        script.raw(f"sysbus LoadBinary @{images / 'v1-a.bin'} 0x08020000")
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {i + 1}")
    script.uart_hub("radio", [(f"n{i}", "usart3") for i in (3, 0, 1, 2, 4)])
    script.raw("logLevel 3").quantum(QUANTUM_S).serial_execution().lift_realtime_hold()
    script.raw(f'python "import sys; sys.path.insert(0, {str(out)!r})"')
    script.raw('python "import sp_witness"')
    script.raw(f'python "sp_witness.setup(monitor, {str(out / "driver.log")!r}, {str(out / "flash.txt")!r})"')
    script.mach_set("n3")
    script.raw('sysbus.usart2 AddLineHook "GW t=" "import sp_witness; sp_witness.gateway_line(line)"')
    script.run_for(TOTAL_S, marks=MARKS, busy=BUSY_MACHINES)  # no more RunFor than this: see sp_witness.py
    script.raw('python "sp_witness.finish()"')
    return script.finish(TOTAL_S)
