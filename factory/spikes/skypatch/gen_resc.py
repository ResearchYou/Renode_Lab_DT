#!/usr/bin/env python3
"""Write the Renode script for one SkyPatch spike experiment.

    gen_resc.py --experiment flash --elf /tmp/sk/build/base/zephyr/zephyr.elf --out-dir /tmp/sk/flash

Experiments: ``flash`` (Q1), ``cut`` and ``dump`` (Q2), ``boot``/``bootB`` (Q3),
``evidence`` (Q4), ``crypto`` (Q5). The runner writes the parsing landmarks
(``RUN_BEGIN``/``RUN_END``, ``CHUNK_LINE``, ``CUT_AT``) with the monitor's ``echo``:
that prints to Renode's output, while ``emulation Log`` aborts the script.

The role word at 0x080FC000 carries the experiment in bits 16-23. ``cut`` adds the
chunk counter address in bits 0-15 and the end of the writable area in bits 24-31.
A boot-chain image is told its slot by the base in bits 0-15.

Boot chain (Q3): the bootloader ELF and the app ELF are both loaded with
``sysbus LoadELF`` (their sections carry their addresses). The reset macro reloads
every image of the chain, so a reset is a power cut that boots the chain again.
The selectors are then written: run ``boot`` with the selector word at 0x08004000
at 0 (slot A), ``bootB`` with 1 (slot B).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from labkit.resc import Resc

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
SYSTICK_HZ = 168_000_000
ROLE_ADDR = 0x080FC000
RAM_PROGRESS_ADDR = 0x2001FFD0
FLASH_END = 0x08060000  # end of sector 6, the last writable byte area of the cut run
SELECTOR_ADDR = 0x08004000
SLOT_A = 0x08020000
SLOT_B = 0x08040000
CANARY_ADDR = 0x2001FFE0
CANARY = 0x5A17CAFE
MARKER_ADDR = 0x2001FFF0
MARKER_BOOT_GOOD = "0x600D4000"  # the bootloader's "slot A passed" mark
Q4_BYTES = 32768
Q4_SLOTS = ((SLOT_A, 512), (SLOT_B, 512))

EXPERIMENTS = {"flash": 1, "cut": 2, "boot": 3, "bootB": 3, "crypto": 4, "dump": 5}
CUT_FIRST_SECONDS = 1.0
CUT_SECOND_SECONDS = 2.0
# The app logs BOOT_TICKS=5 ticks one second apart; the reset comes after 2 of them.
BOOT_AFTER_SECONDS = 7.0
BOOT_BASE = 0x08000000
# The `flash` run ends with the app's `flash_end` line; a few seconds of tail for the
# monitor reads. With stock-driver timing sector 5 already needs 5.9 s to erase.
FLASH_TAIL_SECONDS = 3.0
FLASH_STEP_SECONDS = 0.5
FLASH_LIMIT_SECONDS = 60.0


def role_word(experiment: int, slot: int = 0) -> int:
    """Bits 16-23: experiment. Bits 0-15: slot base or chunk counter address."""
    return experiment << 16 | slot


def cut_role_word() -> int:
    """Bits 0-15: chunk counter, bits 24-31: no high limit, the area ends behind sector 6."""
    return EXPERIMENTS["cut"] << 16 | RAM_PROGRESS_ADDR | (FLASH_END << 8)


def write_bytes(address: int, payload: bytes) -> list[str]:
    """Hex pairs: the monitor's integer parser rejects the 0x prefix on each of them, and it
    read the address as decimal, so the address goes out as a plain number."""
    lines = []
    for at in range(0, len(payload), 16):
        lines.append('sysbus WriteBytes "{}" {}'.format(
            " ".join(f"{byte:02X}" for byte in payload[at:at + 16]), f"0x{address + at:x}"))
    return lines


def script(machine: str = "n0") -> Resc:
    s = Resc()
    s.mach_create(machine)
    s.mach_set(machine)
    s.platform(PLATFORM)
    s.comment("a spinning STM32F4 counts SysTick at the core clock: give it the real 168 MHz")
    s.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
    return s


def run_begin(s: Resc, name: str) -> None:
    s.raw(f'echo "RUN_BEGIN {name}"')


def run_end(s: Resc, name: str) -> None:
    s.raw(f'echo "RUN_END {name}"')


def flash_experiment(elf: Path, out_dir: Path) -> Resc:
    """Polls the run log for the app's `flash_end` line: the 120 s of the plan never end."""
    s = script()
    s.raw(f"sysbus LoadELF @{elf}")
    s.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(EXPERIMENTS['flash'])}")
    log = out_dir / "n0.log"
    s.uart_file("usart2", str(log))
    run_begin(s, "flash")
    steps = int(FLASH_LIMIT_SECONDS / FLASH_STEP_SECONDS)
    for _ in range(steps):
        s.run_for(FLASH_STEP_SECONDS)
        s.raw(f'if ${steps}u "$f=File.ReadAllText @{log}"; if "flash_end" in "$f"; then echo DONE')
    s.comment("were the line missed, the tail seconds and the run end still follow")
    s.run_for(FLASH_TAIL_SECONDS)
    run_end(s, "flash")
    s.quit()
    return s


def simple_experiment(name: str, elf: Path, out_dir: Path, seconds: float) -> Resc:
    s = script()
    s.raw(f"sysbus LoadELF @{elf}")
    s.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(EXPERIMENTS[name])}")
    s.uart_file("usart2", str(out_dir / "n0.log"))
    run_begin(s, name)
    s.run_for(seconds)
    run_end(s, name)
    s.quit()
    return s


def cut_experiment(out_dir: Path, elf: Path) -> Resc:
    s = script()
    s.raw(f"sysbus LoadELF @{elf}")
    for line in write_bytes(SELECTOR_ADDR, b"\xFF" * 16):  # the selector journal, erased
        s.raw(line)
    s.uart_file("usart2", str(out_dir / "n0.log"))
    run_begin(s, "cut_first")
    s.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {cut_role_word()}")
    s.raw(f'echo "CHUNK_LINE {RAM_PROGRESS_ADDR:08X}"')
    s.comment("the reset hits 1 s into the run, landing inside a 512-byte write or between two")
    s.run_for(CUT_FIRST_SECONDS)
    run_end(s, "cut_first")
    s.raw('echo "CUT_AT"')
    s.comment("the power cut (machine Reset reloads the ELF, keeps flash, clears RAM)")
    s.raw("machine Reset")
    s.raw(f'echo "CANARY 0x{CANARY_ADDR:08X}"')
    s.raw(f"sysbus ReadDoubleWord 0x{CANARY_ADDR:08X}")
    s.comment("the next boot runs the read-only dump over what the cut left in slot A")
    s.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(EXPERIMENTS['dump'])}")
    run_begin(s, "cut_second")
    s.run_for(CUT_SECOND_SECONDS)
    run_end(s, "cut_second")
    s.quit()
    return s


def pc_marker(s: Resc, marker_log: bool) -> None:
    """The PC behind an echo marker, then the RAM marker (and the selector on a reset).

    Commands after an `echo` line are logged in full only with a start-up `logLevel`
    line; without it (marker_log) Renode drops their readouts, so they go to the log
    file as commands instead and the echo stays as the point in the monitor output."""
    s.raw('echo "PC_AFTER_RESET"')
    if marker_log:
        s.raw(f"sysbus ReadDoubleWord 0x{MARKER_ADDR:08X}")
        s.raw(f"sysbus ReadDoubleWord 0x{SELECTOR_ADDR:08X}")
        return
    s.raw("cpu PC")
    s.raw(f"sysbus ReadDoubleWord 0x{MARKER_ADDR:08X}")


def boot_experiment(out_dir: Path, boot_elf: Path, elf_a: Path, elf_b: Path, slot_b: bool,
                    trace_slice: bool = False, marker_log: bool = False) -> Resc:
    s = script()
    if marker_log:
        pass
    # The power cut: a reset reloads every image of the chain (keeps flash, clears RAM) and
    # then starts the bootloader from its vector table again, as a card would. `cpu Reset`
    # alone leaves PC 0 (ota-sp2d-boot-6b), so the PC is set to the table entry; that is
    # its reset vector, not a hardcoded handler address.
    # Renode's LoadELF takes one cpu by name, no such thing as the implicit "sysbus" machine:
    # call it on the machine and the cpu (`sysbus LoadELF @...`), as the cc2538 script does.
    # A slot image is the vector.bin header (magic SPK1) followed by the app: the ELF of
    # the slot build starts with the app's own vector table, the .bin made by with_vector()
    # carries the SPK1 header the bootloader checks.
    s.comment("bootloader first, then both slot images (SPK1 header + app) at their slot bases")
    s.raw(f"sysbus LoadELF @{boot_elf}")
    s.raw(f"sysbus LoadBinary @{elf_a} 0x{SLOT_A:08X}")
    s.raw(f"sysbus LoadBinary @{elf_b} 0x{SLOT_B:08X}")
    s.raw('echo "LOADED"')
    s.raw(f'macro reset "sysbus LoadELF @{boot_elf}; sysbus LoadBinary @{elf_a} 0x{SLOT_A:08X}; '
          f"sysbus LoadBinary @{elf_b} 0x{SLOT_B:08X}; sysbus.nvic Frequency {SYSTICK_HZ}; "
          f'sysbus.cpu VectorTableOffset 0x{BOOT_BASE:08X}; sysbus.cpu Reset"')
    s.comment("slot selector: 0 = slot A, 1 = slot B")
    s.raw(f"sysbus WriteDoubleWord 0x{SELECTOR_ADDR:08X} {1 if slot_b else 0}")
    s.uart_file("usart2", str(out_dir / "n0.log"))
    name = "bootB" if slot_b else "boot"
    run_begin(s, name)
    s.comment("table offset before start: the machine start applies the reset from the")
    s.comment("table (SP = word 0, PC = word 1); the same lines are in the reset macro")
    s.raw(f"sysbus.cpu VectorTableOffset 0x{BOOT_BASE:08X}")
    s.raw('echo "CPU_RESET_AT"')
    s.raw('emulation RunFor "00:00:00.000001"')
    s.raw('pause')
    pc_marker(s, marker_log)
    s.raw('echo "TRACE_BEGIN"')
    s.raw('emulation RunFor "00:00:01.000000"')
    s.raw('echo "TRACE_END"')
    for _ in range(2):
        s.run_for(1.0)
        s.raw('echo "MARK"')
        s.raw(f"sysbus ReadDoubleWord 0x{MARKER_ADDR:08X}")
    run_end(s, name)
    s.comment("does the chain boot again and pick from the selector after the power cut?")
    s.raw('echo "RESET_AT"')
    s.raw(f"sysbus ReadDoubleWord 0x{ROLE_ADDR:08X}")
    s.comment("the macro loads every ELF and starts from the vector table again")
    s.raw('echo "CPU_RESET_AT"')
    s.raw("machine Reset")
    pc_marker(s, marker_log)
    run_begin(s, f"{name}_after_reset")
    s.run_for(BOOT_AFTER_SECONDS)
    s.raw('echo "MARK"')
    s.raw(f"sysbus ReadDoubleWord 0x{MARKER_ADDR:08X}")
    s.raw(f"sysbus ReadDoubleWord 0x{SELECTOR_ADDR:08X}")
    run_end(s, f"{name}_after_reset")
    s.quit()
    return s


def evidence_experiment(out_dir: Path, elf: Path, machines: int) -> Resc:
    s = Resc()
    for index in range(machines):
        machine = f"n{index}"
        s.mach_create(machine)
        s.mach_set(machine)
        s.platform(PLATFORM)
        s.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        s.raw(f"sysbus LoadELF @{elf}")
        for line in write_bytes(SELECTOR_ADDR, b"\xFF" * 16):
            s.raw(line)
        s.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(EXPERIMENTS['dump'])}")
        s.uart_file("usart2", str(out_dir / f"{machine}.log"))
    s.mach_set("n0")
    for _ in range(3):
        s.run_for(1.0)
    s.comment("Q4: probe every machine from the monitor, timed by the markers around it")
    s.raw('echo "RUN_BEGIN evidence"')
    s.raw("help sysbus.flash")
    s.raw('echo "Q4_BEGIN ReadBytes"')
    for index in range(machines):
        s.mach_set(f"n{index}")
        s.raw("echo Q4_MACHINE")
        s.raw(f"sysbus ReadBytes 0x{SELECTOR_ADDR:08X} {Q4_BYTES}")
    s.raw('echo "Q4_END ReadBytes"')
    s.raw('echo "Q4_BEGIN slots"')
    for index in range(machines):
        s.mach_set(f"n{index}")
        s.raw("echo Q4_MACHINE")
        for base, length in Q4_SLOTS:
            s.raw(f"sysbus ReadBytes 0x{base:08X} {length}")
    s.raw('echo "Q4_END slots"')
    s.raw('echo "Q4_BEGIN ReadDoubleWord"')
    s.mach_set("n0")
    s.raw("echo Q4_MACHINE")
    for at in range(0, Q4_BYTES, 4):
        s.raw(f"sysbus ReadDoubleWord 0x{SELECTOR_ADDR + at:08X}")
    s.raw('echo "Q4_END ReadDoubleWord"')
    s.raw('echo "RUN_END evidence"')
    s.quit()
    return s


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--experiment", required=True, choices=sorted(EXPERIMENTS) + ["evidence"])
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--elf-b", type=Path, help="slot B app (boot, bootB)")
    parser.add_argument("--boot-elf", type=Path, help="bootloader ELF (boot, bootB)")
    parser.add_argument("--machines", type=int, default=1)
    parser.add_argument("--trace-slice", action="store_true",
                        help="boot: `sysbus.cpu Trace` around the first second, traced PCs in the log")
    parser.add_argument("--marker-log", action="store_true",
                        help="boot: read the RAM marker to the log after every reset")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.elf is None:
        parser.error(f"{args.experiment} needs --elf")
    elf = args.elf.resolve()
    if args.experiment in ("boot", "bootB"):
        if args.elf_b is None or args.boot_elf is None:
            parser.error("boot and bootB need --boot-elf and --elf-b")
        body = boot_experiment(args.out_dir, args.boot_elf.resolve(), elf, args.elf_b.resolve(),
                               args.experiment == "bootB", args.trace_slice, args.marker_log)
    elif args.experiment == "flash":
        body = flash_experiment(elf, args.out_dir)
    elif args.experiment == "cut":
        body = cut_experiment(args.out_dir, elf)
    elif args.experiment == "evidence":
        body = evidence_experiment(args.out_dir, elf, args.machines)
    else:
        body = simple_experiment(args.experiment, elf, args.out_dir, 30.0)
    path = body.write(args.out_dir / f"{args.experiment}.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())