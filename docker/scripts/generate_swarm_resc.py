#!/usr/bin/env python3
"""Generate a deterministic multi-machine Renode BLE scenario."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from ghosttag_journal import (
    PAGE_SIZE,
    clean_tag_history,
    reference_boot,
    reset_tag_history,
    torn_reservation,
)
from ghosttag_secrets import seed_for_tag

sys.path.append(os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit.resc import end_marker, mark_token, pace_mark, paced_run  # noqa: E402


CONFIG_BASE = 0x000FF000
CONFIG_MAGIC = 0x47484F53
JOURNAL_BASE = 0x000FD000
JOURNAL_SIZE = 8192
ROLE_REPLAY = 0x52504C59
RAM_BASE = 0x20000000  # nRF52840: 256 KiB
RAM_SIZE = 0x40000
POWER_CUT_SECOND = 3
# 100 us, as in the other scenarios (docs/renode_primer.md).  Every slice of the run is a whole
# number of quanta, and the pace marks between them count the participant machines' instructions.
QUANTUM_S = 0.0001
SLICES_BEFORE_CUT = 4  # 0.75 s each
SLICES_AFTER_CUT = 5  # 1 s each
# A reset the firmware asks for, or a watchdog, starts again from the vector table in flash.
RESET_MACRO = 'macro reset "sysbus.cpu VectorTableOffset 0x00000000"'


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise SystemExit(f"{name} must be in [{minimum}, {maximum}], got {value}")
    return value


def machine(
    name: str,
    elf: str,
    position: tuple[float, float, float],
    address_id: int,
    seed: int,
    sector: int,
    role_id: int,
    uart_path: str | None = None,
    journal: str = "ghosttag-erased-journal.bin",
) -> list[str]:
    x, y, z = position
    address_low = 0xC0000000 | (address_id & 0x0FFFFFFF)
    address_high = 0x0000D00D | ((address_id & 0xFF) << 16)
    lines = [
        f'mach create "{name}"',
        "machine LoadPlatformDescription @platforms/cpus/nrf52840.repl",
        f"sysbus LoadELF @{elf}",
        f"sysbus LoadBinary @/workspace/build/{journal} 0x{JOURNAL_BASE:08X}",
        f"sysbus WriteDoubleWord 0x100000A0 0x1",
        f"sysbus WriteDoubleWord 0x100000A4 0x{address_low:08X}",
        f"sysbus WriteDoubleWord 0x100000A8 0x{address_high:08X}",
        f"sysbus WriteDoubleWord 0x{CONFIG_BASE:08X} 0x{CONFIG_MAGIC:08X}",
        f"sysbus WriteDoubleWord 0x{CONFIG_BASE + 4:08X} 0x{seed & 0xFFFFFFFF:08X}",
        f"sysbus WriteDoubleWord 0x{CONFIG_BASE + 8:08X} 0x{seed >> 32:08X}",
        f"sysbus WriteDoubleWord 0x{CONFIG_BASE + 12:08X} 0x{sector:08X}",
        f"sysbus WriteDoubleWord 0x{CONFIG_BASE + 16:08X} 0x{role_id:08X}",
        "connector Connect radio ghostAir",
        f"ghostAir SetPosition radio {x:.2f} {y:.2f} {z:.2f}",
    ]
    if not elf.endswith("/gateway/zephyr/zephyr.elf"):  # the participant's machines
        lines.append(RESET_MACRO)
    if uart_path:
        lines.append(f"sysbus.uart0 CreateFileBackend @{uart_path} true")
    lines.extend(["mach clear", ""])
    return lines


def tag_positions(count: int) -> list[tuple[float, float, float]]:
    columns = max(2, math.ceil(math.sqrt(count * 4 / 3)))
    rows = math.ceil(count / columns)
    result = []
    for index in range(count):
        column = index % columns
        row = index // columns
        x = 10.0 + (100.0 * column / max(1, columns - 1))
        y = 10.0 + (78.0 * row / max(1, rows - 1))
        z = float((index * 7) % 9)
        result.append((x, y, z))
    return result


def dump_flash(marker: str) -> list[str]:
    """Print the selected machine's journal from Renode, the trusted side."""
    return [
        f'echo "{marker}-BEGIN"',
        f"sysbus ReadBytes 0x{JOURNAL_BASE:08X} {JOURNAL_SIZE}",
        f'echo "{marker}-END"',
    ]


def main() -> None:
    tag_count = env_int("TAG_COUNT", 6, 2, 64)
    gateway_count = env_int("GATEWAY_COUNT", 3, 1, 3)
    attacker_count = env_int("ATTACKER_COUNT", 2, 2, 8)
    sector = env_int("SECTOR_INDEX", 0, 0, 9999)
    seed_variants = env_int("RENODE_SEED_VARIANTS", 10000, 1, 10000)
    duration = env_int("SIMULATION_SECONDS", 8, 8, 60)
    # 1: tag 1 and tag 2 start with the flash of a tag that has been in use, so
    # the run contains a bad CRC, a rollover and a clean reboot.  0: every tag
    # starts on blank flash (the stimulus up to image gt20).
    level = env_int("GHOSTTAG_LEVEL", 3, 1, 3)
    # Level 1 has no journal: no used flash, no power cut and no flash dumps.
    field_history = env_int("FIELD_HISTORY", 1, 0, 1) if level > 1 else 0
    # `machine Reset` keeps the RAM, so a power cut overwrites it.  1: the cut up to image
    # gt20, only for the mutant matrix.
    cut_keeps_ram = env_int("POWER_CUT_KEEPS_RAM", 0, 0, 1)
    # Renode counts the writes to tag 1's journal and sees their order.  0: only for the host
    # twin, which has no watchpoints; the validator reads the same switch.
    count_writes = env_int("COUNT_JOURNAL_WRITES", 1, 0, 1) if level > 1 else 0
    output = Path(os.environ.get("RESC_OUTPUT", "/workspace/build/ghosttag.resc"))
    output.parent.mkdir(parents=True, exist_ok=True)
    (output.parent / "ghosttag-erased-journal.bin").write_bytes(
        bytes([0xFF]) * JOURNAL_SIZE
    )
    (output.parent / "ghosttag-ram-fill.bin").write_bytes(bytes([0xA5]) * RAM_SIZE)

    tag_id_base = sector * tag_count
    reset_tag = tag_id_base + 1
    journals: dict[int, str] = {}
    torn_page = 0
    if field_history:
        reset_seed = seed_for_tag(reset_tag)
        aged = reset_tag_history(reset_seed, sector)
        clean = clean_tag_history(seed_for_tag(reset_tag + 1), sector)
        torn_page, torn_image = torn_reservation(reference_boot(aged.image, reset_seed))
        for name, data in (
            ("ghosttag-reset-journal.bin", aged.image),
            ("ghosttag-clean-journal.bin", clean.image),
            ("ghosttag-torn-page.bin", torn_image),
        ):
            (output.parent / name).write_bytes(data)
        journals = {
            reset_tag: "ghosttag-reset-journal.bin",
            reset_tag + 1: "ghosttag-clean-journal.bin",
        }
    gateway_positions = [(0.0, 0.0, 8.0), (120.0, 0.0, 8.0), (60.0, 104.0, 8.0)]
    lines = [
        ":name: GhostTag Apocalypse generated swarm",
        "using sysbus",
        f"emulation SetSeed {0x106000 + (sector % seed_variants)}",
        'emulation CreateBLEMedium "ghostAir"',
        "ghostAir SetRangeWirelessFunction 92",
        'emulation SetGlobalQuantum "0.0001"',
        # One machine after the other in each quantum. Without it they run on host threads,
        # and the order of two radio packets inside a quantum differs from run to run.
        "emulation SetGlobalSerialExecution true",
        "",
    ]

    for gateway in range(gateway_count):
        lines.extend(
            machine(
                f"gateway-{gateway}",
                "/workspace/build/gateway/zephyr/zephyr.elf",
                gateway_positions[gateway],
                0xF00000 + sector * 16 + gateway,
                0,
                sector,
                gateway,
                f"/workspace/output/gateway-{gateway}.log",
            )
        )

    for local_index, position in enumerate(tag_positions(tag_count)):
        tag_id = tag_id_base + local_index + 1
        lines.extend(
            machine(
                f"tag-{tag_id}",
                "/workspace/build/tag/zephyr/zephyr.elf",
                position,
                tag_id,
                seed_for_tag(tag_id),
                sector,
                tag_id,
                "/workspace/output/tag-sample.log" if local_index == 0 else None,
                journals.get(tag_id, "ghosttag-erased-journal.bin"),
            )
        )

    for attacker in range(attacker_count - 1):
        rogue_id = tag_id_base + tag_count + 1000 + attacker
        lines.extend(
            machine(
                f"rogue-{attacker}",
                "/workspace/build/tag/zephyr/zephyr.elf",
                (5.0 + attacker * 3.0, 6.0, 1.0),
                rogue_id,
                seed_for_tag(rogue_id),
                sector,
                rogue_id,
            )
        )

    def note(name: str) -> None:
        if count_writes:
            lines.append(f'journal_note "{name}"')

    if count_writes:
        lines.append("include @/workspace/scripts/journal_writes.py")
        lines.append(f'journal_watch "tag-{reset_tag}"')
        note("START")
    replay_address_id = tag_id_base + tag_count + 2000
    participants = [f"tag-{tag_id_base + index + 1}" for index in range(tag_count)]
    participants += [f"rogue-{attacker}" for attacker in range(attacker_count - 1)]
    token = mark_token()
    lines.extend(paced_run(POWER_CUT_SECOND, marks=SLICES_BEFORE_CUT, quantum_s=QUANTUM_S,
                           token=token, busy=participants))
    if level > 1:
        lines.append(f'mach set "tag-{reset_tag}"')
        lines.extend(dump_flash("GT20-JOURNAL-CUT"))
        note("CUT")
    # Trusted power-cut fault: tag 1 loses power, reboots, and loses power again
    # between the body and the commit write of that boot's lease record.  The
    # reset preserves flash, so the next boot must apply the two-lease rule.
    if field_history:
        lines.append(
            "sysbus LoadBinary @/workspace/build/ghosttag-torn-page.bin "
            f"0x{JOURNAL_BASE + torn_page * PAGE_SIZE:08X}"
        )
    elif level > 1:
        lines.append("sysbus WriteDoubleWord 0x000FD028 0x00000000")
    if level > 1:
        lines.extend(dump_flash("GT20-JOURNAL-RESET"))
        note("RESET")  # Renode's own write above may or may not be counted
        lines.append("machine Reset")
        if not cut_keeps_ram:
            lines.append(
                f"sysbus LoadBinary @/workspace/build/ghosttag-ram-fill.bin 0x{RAM_BASE:08X}"
            )
        if count_writes:  # the reset dropped the watchpoints
            lines.append(f'journal_watch "tag-{reset_tag}"')
        lines.extend(["mach clear", ""])
    # After the reset of the power cut: the reset machine's instruction count starts at zero again, and
    # labkit adds what it had executed at the last mark before (the mark sees the count fall).
    lines.append(pace_mark(token, busy=participants))
    lines.extend(
        machine(
            "replay-0",
            "/workspace/build/tag/zephyr/zephyr.elf",
            (7.0, 8.0, 1.0),
            replay_address_id,
            seed_for_tag(reset_tag),
            sector,
            ROLE_REPLAY,
        )
    )
    lines.extend(paced_run(duration - POWER_CUT_SECOND, marks=SLICES_AFTER_CUT, quantum_s=QUANTUM_S,
                           token=token, busy=[*participants, "replay-0"]))
    note("END")
    final_dumps = (
        ("GT20-JOURNAL-END", f"tag-{reset_tag}"),
        ("GT20-JOURNAL-CLEAN", f"tag-{reset_tag + 1}"),
        # The clone runs the participant's firmware on blank flash.
        ("GT20-JOURNAL-FRESH", "rogue-0"),
    )
    for marker, name in final_dumps if level > 1 else ():
        lines.append(f'mach set "{name}"')
        lines.extend(dump_flash(marker))
        lines.append("mach clear")
    # labkit's proof that the run came to its planned end: a file only the grader knows, and the console.
    lines.extend(end_marker(duration))
    lines.extend(["quit", ""])
    output.write_text("\n".join(lines), encoding="utf-8")
    print(
        f"Generated {output}: sector={sector} tags={tag_count} "
        f"gateways={gateway_count} rogues={attacker_count - 1} "
        f"replays=1 power_cuts={int(level > 1)} field_history={field_history} level={level}"
    )


if __name__ == "__main__":
    main()
