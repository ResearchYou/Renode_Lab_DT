#!/usr/bin/env python3
"""Write the Renode script for one SkyPatch reference-station probe case (sp-09 Part A).

    gen_station_probe.py --case factory --bootloader bl.elf --images DIR --out-dir OUT

Cases: factory, trial-ok, trial-bad, trial-cut, torn, full.
The script sets up the journal from records made with common/sp_ref.py, runs one station with
no gateway, and puts the reset macro on the bootloader ELF plus an 0xA5 fill of RAM (128 KiB at
0x20000000) and CCM (64 KiB at 0x10000000) so a driver/self reset is a real power cut.
"""

from __future__ import annotations

import argparse
import os
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
COMMON = TRUSTED / "common"
_spec = importlib.util.spec_from_file_location("sp_ref_probe", COMMON / "sp_ref.py")
_ref = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules["sp_ref_probe"] = _ref
_spec.loader.exec_module(_ref)

PLATFORM = "stm32f4_discovery-kit.repl"
SYSTICK_HZ = 168_000_000
SLOT_A = 0x08020000
SLOT_B = 0x08040000
JOURNAL_BASE = 0x08004000
JOURNAL_PAGE = 0x4000
CASES = ("factory", "trial-ok", "trial-bad", "trial-cut", "torn", "full")
TOTAL_US = {
    "factory": 3_000_000,
    "trial-ok": 9_000_000,
    "trial-bad": 20_000_000,
    "trial-cut": 9_000_000,
    "torn": 8_000_000,
    "full": 6_000_000,
}


def rec(gen: int, active: int = 0, pending: int = 1, trial: int = 1, attempts: int = 0,
        counter: int = 1) -> bytes:
    return _ref.journal_pack(_ref.JournalRecord(
        generation=gen, active_slot=active, pending_slot=pending, trial=trial,
        attempts=attempts, security_counter=counter, ota_image_id=0, ota_progress=0))


def page_with(records: list[bytes]) -> bytes:
    page = bytearray(b"\xff" * JOURNAL_PAGE)
    for i, r in enumerate(records):
        page[i * 32:(i + 1) * 32] = r
    return bytes(page)


def driver_source(case: str, out_dir: Path) -> str:
    drv_path = str((out_dir / "driver.log").resolve())
    flash_path = str((out_dir / "flash.txt").resolve())
    self_hook = case == "trial-bad" and os.environ.get("SP_RESET_HOOK", "0") == "1"
    return '''import System
from System.IO import StreamWriter

MON = None
DRV = None
CASE = %(case)r
TOTAL_US = %(total)d
DRV_PATH = %(drv)r
FLASH_PATH = %(flash)r
SELF_HOOK = %(self_hook)r
now_us = 0
jump_us = -1
cut_done = False
torn_done = False
pending_action = [None]

def _dur(us):
    s, us2 = divmod(int(us), 1000000)
    return "00:%%02d:%%02d.%%06d" %% (s // 60, s %% 60, us2)

def _hooks():
    MON.Parse('sysbus.usart2 AddLineHook "BL jump " "import sp_probe_drv; sp_probe_drv.on_jump(line)"')
    MON.Parse('sysbus.usart2 AddLineHook "BL torn_probe" "import sp_probe_drv; sp_probe_drv.on_torn(line)"')
    MON.Parse('sysbus.usart2 AddLineHook "APP REBOOT_REQ" "import sp_probe_drv; sp_probe_drv.on_reboot(line)"')

def _reset():
    MON.Parse('mach set "n0"')
    MON.Parse("machine Reset")
    _hooks()

def _log_reset(reason):
    DRV.WriteLine("DRV t=%%d RESET st=1 reason=%%s" %% (now_us, reason))
    _reset()

def _log_cut(reason):
    DRV.WriteLine("DRV t=%%d CUT st=1 reason=%%s" %% (now_us, reason))
    _reset()

def on_jump(line):
    global jump_us
    if CASE == "trial-cut" and "BL jump slot=B trial=1" in line and jump_us < 0:
        jump_us = now_us

def on_torn(line):
    global torn_done
    if CASE == "torn" and not torn_done:
        torn_done = True
        pending_action[0] = "torn"

def on_reboot(line):
    if CASE == "trial-bad" and SELF_HOOK:
        pending_action[0] = "self"

def _dump():
    flw = StreamWriter(FLASH_PATH, False)
    flw.AutoFlush = True
    MON.Parse('mach set "n0"')
    sb = MON.Machine["sysbus"]
    for label, addr, size in (("journal0", 0x08004000, 0x4000),
                              ("journal1", 0x08008000, 0x4000),
                              ("slotA", 0x08020000, 512),
                              ("slotB", 0x08040000, 512)):
        data = sb.ReadBytes(addr, size)
        text = "".join("%%02X" %% (b & 0xFF) for b in data)
        flw.WriteLine("FLASH st=1 addr=0x%%08X data=%%s" %% (addr, text))
    flw.Close()

def run(monitor):
    global MON, DRV, now_us, jump_us, cut_done, torn_done
    MON = monitor
    DRV = StreamWriter(DRV_PATH, False)
    DRV.AutoFlush = True
    now_us = 0
    jump_us = -1
    cut_done = False
    torn_done = False
    pending_action[0] = None
    _hooks()
    while now_us < TOTAL_US:
        delta = 10000
        if now_us + delta > TOTAL_US:
            delta = TOTAL_US - now_us
        monitor.Parse('emulation RunFor "' + _dur(delta) + '"')
        now_us += delta
        if pending_action[0] == "torn":
            pending_action[0] = None
            _log_cut("torn")
        elif pending_action[0] == "self":
            pending_action[0] = None
            _log_reset("self")
        if CASE == "trial-ok" and now_us >= 4000000 and not cut_done:
            cut_done = True
            _log_cut("cut-4s")
        if CASE == "trial-cut" and jump_us >= 0 and now_us >= jump_us + 1000000 and not cut_done:
            cut_done = True
            _log_cut("trial-cut")
    print("PROBE-DRV emulation done now_us=%%d" %% now_us)
    _dump()
    print("PROBE-DRV dump done")
    DRV.Close()
''' % {
        "case": case, "total": TOTAL_US[case], "drv": drv_path, "flash": flash_path,
        "self_hook": self_hook,
    }


def build_script(case: str, bootloader: Path, images: Path, out_dir: Path) -> str:
    if case not in CASES:
        raise SystemExit(f"unknown case {case}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ff_32k.bin").write_bytes(b"\xff" * 32768)
    (out_dir / "ff_256k.bin").write_bytes(b"\xff" * 262144)
    (out_dir / "ram_a5_128k.bin").write_bytes(b"\xa5" * 131072)
    (out_dir / "ccm_a5_64k.bin").write_bytes(b"\xa5" * 65536)
    lines: list[str] = []
    add = lines.append
    add(f"# SkyPatch reference station probe: {case}")
    add("path add @/opt/renode")
    add("path add @/opt/renode/platforms/boards")
    add('mach create "n0"')
    add('mach set "n0"')
    add(f"machine LoadPlatformDescription @{PLATFORM}")
    add(f"sysbus.nvic Frequency {SYSTICK_HZ}")
    add(f'macro reset "sysbus LoadELF @{bootloader}; sysbus.nvic Frequency {SYSTICK_HZ}; '
        f'sysbus LoadBinary @{out_dir / "ram_a5_128k.bin"} 0x20000000; '
        f'sysbus LoadBinary @{out_dir / "ccm_a5_64k.bin"} 0x10000000"')
    add(f"sysbus LoadELF @{bootloader}")
    add(f"sysbus.usart2 CreateFileBackend @{out_dir / 'n0.log'} true")
    add("logLevel 3")
    add('emulation SetGlobalQuantum "00:00:00.000100"')
    add(f"sysbus LoadBinary @{out_dir / 'ff_32k.bin'} 0x08004000")
    add(f"sysbus LoadBinary @{out_dir / 'ff_256k.bin'} 0x08020000")
    if case == "trial-ok" or case == "trial-bad" or case == "trial-cut" or case == "torn":
        (out_dir / "journal.bin").write_bytes(page_with([rec(1)]))
        add(f"sysbus LoadBinary @{out_dir / 'journal.bin'} 0x08004000")
    elif case == "full":
        records = [rec(i + 1) for i in range(511)]
        (out_dir / "journal.bin").write_bytes(page_with(records))
        add(f"sysbus LoadBinary @{out_dir / 'journal.bin'} 0x08004000")
    add(f"sysbus LoadBinary @{images / 'slot_a.bin'} 0x{SLOT_A:08X}")
    if case == "trial-bad":
        add(f"sysbus LoadBinary @{images / 'slot_b_bad.bin'} 0x{SLOT_B:08X}")
    elif case != "factory":
        add(f"sysbus LoadBinary @{images / 'slot_b.bin'} 0x{SLOT_B:08X}")
    (out_dir / "sp_probe_drv.py").write_text(driver_source(case, out_dir))
    add(f'python "import sys; sys.path.insert(0, {str(out_dir.resolve())!r})"')
    add('python "import sp_probe_drv"')
    add('python "sp_probe_drv.run(monitor)"')
    add("quit")
    text = "\n".join(lines) + "\n"
    (out_dir / "probe.resc").write_text(text)
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", required=True, choices=CASES)
    ap.add_argument("--bootloader", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)
    build_script(args.case, args.bootloader.resolve(), args.images.resolve(),
                 args.out_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())