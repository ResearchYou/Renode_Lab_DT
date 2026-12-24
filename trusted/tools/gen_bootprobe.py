#!/usr/bin/env python3
"""Write the Renode script for a SkyPatch boot-chain probe case (sp-08).

    gen_bootprobe.py --case chain-a --bootloader bl.elf --images DIR --out-dir OUT

Cases: chain-a, chain-b, chain-reset, chain-badsig, chain-badhash, chain-none.
The script sets sectors 1-2 and slots A/B to 0xFF first (two sysbus LoadBinary of 0xFF files,
32 KiB at 0x08004000 and 256 KiB at 0x08020000), loads the slot images with sysbus LoadBinary,
writes the active-slot word at 0x08004000 (0xFFFFFFFE = A, 0xFFFFFFFC = B), runs one machine
and defines the reset macro to reload ONLY the bootloader ELF.
"""

from __future__ import annotations

import argparse
from pathlib import Path

PLATFORM = "stm32f4_discovery-kit.repl"
SYSTICK_HZ = 168_000_000
ACTIVE_ADDR = 0x08004000
SLOT_A = 0x08020000
SLOT_B = 0x08040000
ACTIVE_A = 0xFFFFFFFE
ACTIVE_B = 0xFFFFFFFC
PATTERN_ADDR = SLOT_B + 0x8000
SECTOR2_ADDR = 0x08008000
INJECT_BYTES = (0x41, 0x30, 0x79, 0x00, 0xFE)

# case -> (active word, slot A image, slot B image, badhash flip, run seconds, inject, reset)
CASES = {
    "chain-a": (ACTIVE_A, "slot_a.bin", "slot_b.bin", False, 6.0, True, False),
    "chain-b": (ACTIVE_B, "slot_a.bin", "slot_b.bin", False, 6.0, True, False),
    "chain-reset": (ACTIVE_A, "slot_a.bin", "slot_b.bin", False, 3.5, False, True),
    "chain-badsig": (ACTIVE_A, "forged_a.bin", "slot_b.bin", False, 6.0, False, False),
    "chain-badhash": (ACTIVE_A, "slot_a.bin", "slot_b.bin", True, 6.0, False, False),
    "chain-none": (ACTIVE_A, "forged_a.bin", "forged_b.bin", False, 5.0, False, False),
}


def dur(seconds: float) -> str:
    us = int(round(seconds * 1_000_000))
    s, us2 = divmod(us, 1_000_000)
    return f"00:00:{s:02d}.{us2:06d}"


def build_script(case: str, bootloader: Path, images: Path, out_dir: Path,
                 wall_timing: bool = False) -> str:
    if case not in CASES:
        raise SystemExit(f"unknown case {case}")
    active, img_a, img_b, flip, run_s, inject, reset = CASES[case]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ff_32k.bin").write_bytes(b"\xff" * 32768)
    (out_dir / "ff_256k.bin").write_bytes(b"\xff" * 262144)
    lines: list[str] = []
    add = lines.append
    add(f"# SkyPatch boot-chain probe: {case}")
    add("path add @/opt/renode")
    add("path add @/opt/renode/platforms/boards")
    add('mach create "n0"')
    add('mach set "n0"')
    add(f"machine LoadPlatformDescription @{PLATFORM}")
    add(f"sysbus.nvic Frequency {SYSTICK_HZ}")
    add(f'macro reset "sysbus LoadELF @{bootloader}; sysbus.nvic Frequency {SYSTICK_HZ}"')
    add(f"sysbus LoadELF @{bootloader}")
    add(f"sysbus.usart2 CreateFileBackend @{out_dir / 'n0.log'} true")
    add(f"sysbus.usart3 CreateFileBackend @{out_dir / 'uart3.log'} true")
    add("logLevel 3")
    add('emulation SetGlobalQuantum "00:00:00.000100"')
    if wall_timing:
        wall_path = out_dir / "wall.txt"
        app_path = out_dir / "app_time.txt"
        (out_dir / "bp_hook.py").write_text(
            "import System\n"
            f"HOOK_PATH = {str(wall_path)!r}\n"
            f"APP_PATH = {str(app_path)!r}\n"
            "def line_hook(line, mon):\n"
            "    f = open(HOOK_PATH, 'a')\n"
            "    f.write('%s\\t%d\\n' % (line.strip(), System.DateTime.UtcNow.Ticks))\n"
            "    f.close()\n"
            "def time_hook(line, mon):\n"
            "    f = open(APP_PATH, 'a')\n"
            "    f.write('%s\\t%s\\n' % (line.strip(), str(mon.Machine.ElapsedVirtualTime.TimeElapsed)))\n"
            "    f.close()\n"
        )
        add(f"python \"import sys; sys.path.insert(0, {str(out_dir)!r})\"")
        add('python "import bp_hook"')
        add('sysbus.usart2 AddLineHook "BL " "import bp_hook; bp_hook.line_hook(line, monitor)"')
        add('sysbus.usart2 AddLineHook "APP slot=" "import bp_hook; bp_hook.time_hook(line, monitor)"')
    add("python \"import System; print('PROBE fill_t0=' + str(System.DateTime.UtcNow.Ticks))\"")
    add(f"sysbus LoadBinary @{out_dir / 'ff_32k.bin'} 0x{0x08004000:08X}")
    add(f"sysbus LoadBinary @{out_dir / 'ff_256k.bin'} 0x{SLOT_A:08X}")
    add("python \"import System; print('PROBE fill_t1=' + str(System.DateTime.UtcNow.Ticks))\"")
    add(f"sysbus LoadBinary @{images / img_a} 0x{SLOT_A:08X}")
    add(f"sysbus LoadBinary @{images / img_b} 0x{SLOT_B:08X}")
    add(f"sysbus WriteDoubleWord 0x{ACTIVE_ADDR:08X} 0x{active:08X}")
    if flip:
        # Flip one payload bit of slot A after loading it: the hash check must reject it.
        add("python \"sb = monitor.Machine['sysbus']; w = sb.ReadDoubleWord(0x08020500); "
            "sb.WriteDoubleWord(0x08020500, w ^ 1); print('PROBE flip done')\"")
    if reset:
        add(f'emulation RunFor "{dur(3.5)}"')
        add("python \"sb = monitor.Machine['sysbus']; b = list(sb.ReadBytes(0x08048000, 64)); "
            "print('PROBE pre_pat=' + ''.join(['%02X' % x for x in b])); "
            "print('PROBE pre_word=%08X' % sb.ReadDoubleWord(0x08008000))\"")
        add("machine Reset")
        add("python \"sb = monitor.Machine['sysbus']; b = list(sb.ReadBytes(0x08048000, 64)); "
            "print('PROBE post_pat=' + ''.join(['%02X' % x for x in b])); "
            "print('PROBE post_word=%08X' % sb.ReadDoubleWord(0x08008000))\"")
        add(f'emulation RunFor "{dur(2.0)}"')
        add("python \"sb = monitor.Machine['sysbus']; b = list(sb.ReadBytes(0x08048000, 64)); "
            "print('PROBE final_pat=' + ''.join(['%02X' % x for x in b])); "
            "print('PROBE final_word=%08X' % sb.ReadDoubleWord(0x08008000))\"")
    elif inject:
        add(f'emulation RunFor "{dur(1.5)}"')
        for byte in INJECT_BYTES:
            add(f"python \"u = monitor.Machine['sysbus.usart3']; u.WriteChar(0x{byte:02X})\"")
            add(f'emulation RunFor "{dur(0.05)}"')
        rest = run_s - 1.5 - 0.05 * len(INJECT_BYTES)
        add(f'emulation RunFor "{dur(rest)}"')
    else:
        add(f'emulation RunFor "{dur(run_s)}"')
    add("quit")
    text = "\n".join(lines) + "\n"
    (out_dir / "probe.resc").write_text(text)
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", required=True, choices=sorted(CASES))
    ap.add_argument("--bootloader", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--wall-timing", action="store_true")
    args = ap.parse_args(argv)
    build_script(args.case, args.bootloader.resolve(), args.images.resolve(),
                 args.out_dir.resolve(), wall_timing=args.wall_timing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
