#!/usr/bin/env python3
"""Write the Renode script for the SkyPatch winter power-cut/dump run (sp-06).

    gen_resc_run.py --gateway gw.elf --station ts.elf --images /tmp/img --out-dir /tmp/winter

The script is the gateway transfer topology of gen_resc_gw.py with three stations (n0..n2)
and gateway n3 on the radio hub, plus an IronPython driver embedded in the .resc:

  * the plan table offers v2 (image 3, v2-b, target slot B) to every station at 5 s and then
    every 4 s (29 entries, station 0 = all stations) so a station that was reset gets the
    offer again and resumes from its flash progress marker;
  * power cut of st-A at the first gateway rx GET whose offset is past SP_CUT_A_PCT % of
    the image (default 40; logged `DRV t=<us> CUT st=1 reason=durable-40 off=<off>`);
  * power cut of st-C SP_CUT_C_MS ms after its RESULT ok frame was sent (default 2; the
    hook fires on the gateway rx RESULT ok line, about 1.3 ms after the station sent it;
    `DRV ... CUT st=3 reason=commit`);
  * power cut of st-B SP_CUT_B_MS ms after its first trial HELLO (default 0; reference) or
    at 40 s for the test station (`DRV ... CUT st=2 reason=trial`);
  * each cut writes the cut time to flash sector 4 for the fresh boot's timeline, then
    `mach set nX; machine Reset` (the reset macro reloads the ELF and keeps flash);
  * at 120 s it reads each station's journal sectors 1-2 (0x08004000, 0x08008000) and the
    first 512 bytes of slots A and B with `sysbus.ReadBytes` and writes 12 `FLASH` lines.

Output files in out-dir: n3.log (gateway UART), n0.log..n2.log (stations), driver.log (DRV
lines), flash.txt (FLASH blocks). Options: --slice-ms N runs the sliced driver (default 1 ms);
--hook-only runs one RunFor with no slicing and cuts from the gateway UART2 AddLineHook via
the generated sp_hook.py module (the default of run_winter.sh).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

for _p in ("/opt/labkit", str(Path(__file__).resolve().parent.parent.parent / "labkit")):
    sys.path.insert(0, _p)

from labkit.resc import Resc  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
PLAN_TABLE_ADDR = 0x080E0000
IMAGE_BASE = 0x08080000
IMAGE_STRIDE = 0x10000
IMAGES = ("v1-a", "v1-b", "v2-a", "v2-b", "v2-bad")
QUANTUM_S = 0.0005
SYSTICK_HZ = 168_000_000
SECONDS = 102.0
OFFER_START_MS = 1000
OFFER_PERIOD_MS = 4000
IMAGE_SIZE = 32768
# Raider n4 flash: the four attack images (sp11/sp12). Same addresses in the raider firmware.
RAIDER_IMG_ADDRS = (0x08080000, 0x08090000, 0x080A0000, 0x080B0000)
RAIDER_IMAGES = ("forged", "truncated", "v0-a", "v1-a")
RAIDER_ROLE = 4
CUT_A_PCT = 40
CUT_B_DELAY_US = 0
CUT_C_DELAY_US = 2000
CUT_B_US = 40_000_000
BOOT_TIME_MAGIC = 0x53504254
BOOT_TIME_ADDR = 0x08010000
DUMPS = (
    ("journal sector 1", 0x08004000, 0x4000),
    ("journal sector 2", 0x08008000, 0x4000),
    ("slot A head", 0x08020000, 512),
    ("slot B head", 0x08040000, 512),
)


def offer_times_ms(seconds: float = SECONDS) -> list[int]:
    """Offer times: 5 s, then every 4 s, fitting the 32-entry plan table."""
    end_ms = int(seconds * 1000)
    times = list(range(OFFER_START_MS, end_ms, OFFER_PERIOD_MS))
    return times[:31]


def plan_lines(seconds: float = SECONDS, reference: bool = False) -> list[str]:
    """Plan table words: count, then (t_ms, station=0 all, image=3 v2-b) per offer.
    Reference mode adds the v2-bad (image 4) push to st-B at 60 s (gateway waits for its
    CONFIRMED)."""
    times = offer_times_ms(seconds)
    entries = [(t_ms, 0, 3) for t_ms in times]
    if reference:
        entries.append((60000, 2, 4))
    words: list[int] = [len(entries)]
    for t_ms, st, img in entries:
        words += [t_ms, st, img]
    return [f"sysbus WriteDoubleWord 0x{PLAN_TABLE_ADDR + 4 * i:08X} {w}"
            for i, w in enumerate(words)]


def cut_a_triggered(offset: int, image_size: int = IMAGE_SIZE,
                    pct: int = CUT_A_PCT) -> bool:
    """True at the first GET whose offset is past pct % of the image."""
    if image_size <= 0:
        return False
    return offset * 100 >= pct * image_size


def cut_params(env: dict[str, str] | None = None) -> tuple[int, int, int]:
    """Read SP_CUT_A_PCT (default 40), SP_CUT_B_MS (default 0), SP_CUT_C_MS (default 2)."""
    source = os.environ if env is None else env
    try:
        pct = int(source.get("SP_CUT_A_PCT", str(CUT_A_PCT)))
        b_ms = int(source.get("SP_CUT_B_MS", str(CUT_B_DELAY_US // 1000)))
        c_ms = int(source.get("SP_CUT_C_MS", str(CUT_C_DELAY_US // 1000)))
    except ValueError as exc:
        raise SystemExit(f"cut parameters must be integers: {exc}")
    if not 0 < pct <= 100:
        raise SystemExit(f"SP_CUT_A_PCT must be in 1..100 (got {pct})")
    if b_ms < 0 or c_ms < 0:
        raise SystemExit(f"cut delays must be >= 0 (got B={b_ms}, C={c_ms})")
    return pct, b_ms * 1000, c_ms * 1000


def load_image_lines(image_dir: Path) -> list[str]:
    lines = []
    for i, name in enumerate(IMAGES):
        path = image_dir / f"{name}.bin"
        if not path.is_file():
            raise SystemExit(f"missing image {path}")
        lines.append(f"sysbus LoadBinary @{path.resolve()} 0x{IMAGE_BASE + i * IMAGE_STRIDE:08X}")
    return lines


def hook_module_source(seconds: float = SECONDS, reference: bool = False,
                       cut_a_pct: int = CUT_A_PCT, cut_b_delay_us: int = CUT_B_DELAY_US,
                       cut_c_delay_us: int = CUT_C_DELAY_US, profile_slice_us: int = 0,
                       machines: int = 5) -> str:
    """Self-contained IronPython module imported by the gateway-line hook in hook-only mode."""
    dumps = ", ".join(
        "(%r, 0x%08X, %d)" % (label, addr, size) for label, addr, size in DUMPS
    )
    return '''import System
from System.IO import StreamWriter

MON = None
DRV = None
TOTAL_US = %(total)d
IMAGE_SIZE = %(image_size)d
CUT_A_PCT = %(cut_a_pct)d
CUT_B_US = %(cut_b)d
CUT_B_DELAY_US = %(cut_b_delay)d
CUT_C_DELAY_US = %(cut_c_delay)d
STEP_US = 5000
USE_LOOP = CUT_B_DELAY_US > 0 or CUT_C_DELAY_US > 2000
PROFILE_US = %(profile_us)d
STOP_SLICE_US = 100000
MACHINES = %(machines)d
REFERENCE = %(reference)r
BOOT_TIME_ADDR = 0x%(boot_addr)08X
BOOT_TIME_MAGIC = 0x%(boot_magic)08X
DUMPS = [%(dumps)s]
now_us = 0
image_size = IMAGE_SIZE
cut_a_done = False
cut_b_done = False
cut_c_done = False
cut_b_at = None
cut_c_at = None
v2bad_seen = False
v2bad_trial_seen = False
stop_seen = False

def _dur(us):
    s, us2 = divmod(int(us), 1000000)
    return "00:%%02d:%%02d.%%06d" %% (s // 60, s %% 60, us2)

def _cut(st, reason, t_us, off=None):
    extra = "" if off is None else " off=%%d" %% off
    DRV.WriteLine("DRV t=%%d CUT st=%%d reason=%%s%%s" %% (t_us, st, reason, extra))
    MON.Parse('mach set "n%%d"' %% (st - 1))
    MON.Parse("sysbus WriteDoubleWord 0x%%08X %%d" %% (BOOT_TIME_ADDR, BOOT_TIME_MAGIC))
    MON.Parse("sysbus WriteDoubleWord 0x%%08X %%d" %%
              (BOOT_TIME_ADDR + 4, (t_us + 1000) & 0xFFFFFFFF))
    MON.Parse("machine Reset")

def hook_line(line):
    global now_us, image_size, cut_a_done, cut_b_done, cut_c_done, cut_b_at, cut_c_at
    global v2bad_seen, v2bad_trial_seen, stop_seen
    parts = line.split()
    if len(parts) < 5 or parts[0] != "GW" or not parts[1].startswith("t="):
        return
    direction = parts[2]
    ftype = parts[3]
    try:
        t_us = int(parts[1][2:])
    except ValueError:
        return
    fields = {}
    for q in parts[4:]:
        if "=" in q:
            k, v = q.split("=", 1)
            try:
                fields[k] = int(v)
            except ValueError:
                fields[k] = v
    if "size" in fields and isinstance(fields["size"], int) and fields["size"] > 0:
        image_size = fields["size"]
    if direction == "tx" and ftype == "OFFER" and fields.get("st") == 2 \
            and fields.get("id") == 4:
        v2bad_seen = True
    if v2bad_seen and direction == "rx" and ftype == "HELLO" \
            and fields.get("st") == 2 and fields.get("slot") == 0 \
            and fields.get("ver") == 2:
        v2bad_trial_seen = True
    if v2bad_trial_seen and direction == "rx" and ftype == "HELLO" \
            and fields.get("st") == 2 and fields.get("slot") == 1 \
            and fields.get("ver") == 2:
        stop_seen = True
    if direction == "rx" and ftype == "GET" and fields.get("st") == 1 and not cut_a_done:
        off = fields.get("off", 0)
        if off * 100 >= CUT_A_PCT * image_size:
            _cut(1, "durable-%%d" %% CUT_A_PCT, t_us, off)
            cut_a_done = True
    if direction == "rx" and ftype == "RESULT" and fields.get("st") == 3 \
            and fields.get("code") == 0 and not cut_c_done and cut_c_at is None:
        if CUT_C_DELAY_US == 0 or not USE_LOOP:
            _cut(3, "commit", t_us)
            cut_c_done = True
        else:
            cut_c_at = t_us + CUT_C_DELAY_US
    if REFERENCE:
        if direction == "rx" and ftype == "HELLO" and fields.get("st") == 2 \
                and fields.get("slot") == 1 and fields.get("ver") == 2 \
                and not cut_b_done and cut_b_at is None:
            if CUT_B_DELAY_US == 0 or not USE_LOOP:
                _cut(2, "trial", t_us)
                cut_b_done = True
            else:
                cut_b_at = t_us + CUT_B_DELAY_US
    elif not cut_b_done and t_us >= CUT_B_US:
        _cut(2, "trial", t_us)
        cut_b_done = True

def _dump(flwriter):
    for st in (1, 2, 3):
        MON.Parse('mach set "n%%d"' %% (st - 1))
        sysbus = MON.Machine["sysbus"]
        for label, addr, size in DUMPS:
            data = sysbus.ReadBytes(addr, size)
            text = "".join("%%02X" %% (b & 0xFF) for b in data)
            flwriter.WriteLine("FLASH st=%%d addr=0x%%08X data=%%s" %% (st, addr, text))

def run(monitor, drv_path, flash_path, profile_path=None):
    global MON, DRV, now_us, image_size, cut_a_done, cut_b_done, cut_c_done
    global cut_b_at, cut_c_at, v2bad_seen, v2bad_trial_seen, stop_seen
    MON = monitor
    DRV = StreamWriter(drv_path, False)
    DRV.AutoFlush = True
    flw = StreamWriter(flash_path, False)
    flw.AutoFlush = True
    pf = StreamWriter(profile_path, False) if profile_path else None
    if pf is not None:
        pf.AutoFlush = True
    now_us = 0
    image_size = IMAGE_SIZE
    cut_a_done = False
    cut_b_done = False
    cut_c_done = False
    cut_b_at = None
    cut_c_at = None
    v2bad_seen = False
    v2bad_trial_seen = False
    stop_seen = False
    if PROFILE_US > 0:
        while now_us < TOTAL_US:
            delta = PROFILE_US
            if now_us + delta > TOTAL_US:
                delta = TOTAL_US - now_us
            t0 = System.DateTime.UtcNow.Ticks
            MON.Parse('emulation RunFor "' + _dur(delta) + '"')
            t1 = System.DateTime.UtcNow.Ticks
            now_us += delta
            if pf is not None:
                pf.WriteLine("PROFILE t0_us=%%d t1_us=%%d wall_ms=%%d machines=%%d" %%
                             (now_us - delta, now_us, (t1 - t0) / 10000, MACHINES))
    else:
        while now_us < TOTAL_US and not stop_seen:
            delta = STEP_US if USE_LOOP else STOP_SLICE_US
            if USE_LOOP:
                for due in (cut_b_at, cut_c_at):
                    if due is not None and due > now_us and now_us + delta > due:
                        delta = due - now_us
            if now_us + delta > TOTAL_US:
                delta = TOTAL_US - now_us
            if delta <= 0:
                delta = 1
            MON.Parse('emulation RunFor "' + _dur(delta) + '"')
            now_us += delta
            if cut_b_at is not None and not cut_b_done and now_us >= cut_b_at:
                _cut(2, "trial", cut_b_at)
                cut_b_done = True
            if cut_c_at is not None and not cut_c_done and now_us >= cut_c_at:
                _cut(3, "commit", cut_c_at)
                cut_c_done = True
    if stop_seen:
        DRV.WriteLine("DRV t=%%d STOP reason=evidence" %% now_us)
    print("WINTER-DRV emulation done now_us=%%d" %% now_us)
    _dump(flw)
    print("WINTER-DRV dump done")
    DRV.Close()
    flw.Close()
    if pf is not None:
        pf.Close()
''' % {
        "total": int(seconds * 1_000_000), "image_size": IMAGE_SIZE,
        "cut_a_pct": cut_a_pct, "cut_b": CUT_B_US, "cut_b_delay": cut_b_delay_us,
        "cut_c_delay": cut_c_delay_us, "reference": reference,
        "boot_addr": BOOT_TIME_ADDR, "boot_magic": BOOT_TIME_MAGIC, "dumps": dumps,
        "profile_us": profile_slice_us, "machines": machines,
    }


def driver_script(out_dir: Path, seconds: float = SECONDS, slice_ms: float = 1.0,
                  hook_only: bool = False, reference: bool = False,
                  cut_a_pct: int = CUT_A_PCT, cut_b_delay_us: int = CUT_B_DELAY_US,
                  cut_c_delay_us: int = CUT_C_DELAY_US) -> str:
    """IronPython driver embedded in the .resc (Renode's python command is IronPython 2.7)."""
    drv = str((out_dir / "driver.log").resolve())
    fl = str((out_dir / "flash.txt").resolve())
    hook = str((out_dir / "hook.log").resolve())
    dumps = ", ".join(
        "(%r, 0x%08X, %d)" % (label, addr, size) for label, addr, size in DUMPS
    )
    step = max(1, int(round(slice_ms * 1000.0)))
    return '''import System
from System.IO import FileStream, FileMode, FileAccess, FileShare, StreamWriter

DRV_PATH = %(drv)r
FLASH_PATH = %(fl)r
HOOK_PATH = %(hook)r
TOTAL_US = %(total)d
STEP_US = %(step)d
HOOK_ONLY = %(hook_only)r
IMAGE_SIZE = %(image_size)d
CUT_A_PCT = %(cut_a_pct)d
CUT_B_US = %(cut_b)d
CUT_B_DELAY_US = %(cut_b_delay)d
CUT_C_DELAY_US = %(cut_c_delay)d
REFERENCE = %(reference)r
BOOT_TIME_ADDR = 0x%(boot_addr)08X
BOOT_TIME_MAGIC = 0x%(boot_magic)08X
DUMPS = [%(dumps)s]
GW_LINES = []
v2bad_seen = False
v2bad_trial_seen = False
stop_seen = False

def _dur(us):
    s, us2 = divmod(int(us), 1000000)
    return "00:%%02d:%%02d.%%06d" %% (s // 60, s %% 60, us2)

def _cut(drv, st, reason, t_us, off=None):
    extra = "" if off is None else " off=%%d" %% off
    drv.WriteLine("DRV t=%%d CUT st=%%d reason=%%s%%s" %% (t_us, st, reason, extra))
    monitor.Parse('mach set "n%%d"' %% (st - 1))
    # The fresh boot starts its TS timeline at this cut time (1 ms after it) while its own
    # k_uptime restarts at 0; flash sectors 1-2, 5, 6 and the ELF are untouched by the reset.
    monitor.Parse("sysbus WriteDoubleWord 0x%%08X %%d" %% (BOOT_TIME_ADDR, BOOT_TIME_MAGIC))
    monitor.Parse("sysbus WriteDoubleWord 0x%%08X %%d" %%
                  (BOOT_TIME_ADDR + 4, (t_us + 1000) & 0xFFFFFFFF))
    monitor.Parse("machine Reset")

def _dump(flwriter):
    for st in (1, 2, 3):
        monitor.Parse('mach set "n%%d"' %% (st - 1))
        sysbus = monitor.Machine["sysbus"]
        for label, addr, size in DUMPS:
            data = sysbus.ReadBytes(addr, size)
            text = "".join("%%02X" %% (b & 0xFF) for b in data)
            flwriter.WriteLine("FLASH st=%%d addr=0x%%08X data=%%s" %% (st, addr, text))

def _parse_gw(line):
    parts = line.split()
    if len(parts) < 5 or parts[0] != "GW" or not parts[1].startswith("t="):
        return None
    direction = parts[2]
    ftype = parts[3]
    fields = {}
    for p in parts[4:]:
        if "=" in p:
            k, v = p.split("=", 1)
            try:
                fields[k] = int(v)
            except ValueError:
                fields[k] = v
    try:
        t_us = int(parts[1][2:])
    except ValueError:
        t_us = None
    return direction, ftype, fields, t_us

def hook_line(line):
    # Called from the gateway UART2 AddLineHook during a single RunFor: cut immediately on
    # the same gateway condition as the sliced driver. No emulation slicing, no hook.log.
    global now_us, image_size, cut_a_done, cut_b_done, cut_c_done, cut_b_at, cut_c_at
    global v2bad_seen, v2bad_trial_seen, stop_seen
    parsed = _parse_gw(line)
    if parsed is None:
        return
    direction, ftype, fields, t_us = parsed
    if t_us is not None and t_us > now_us:
        now_us = t_us
    if "size" in fields and isinstance(fields["size"], int) and fields["size"] > 0:
        image_size = fields["size"]
    if direction == "tx" and ftype == "OFFER" and fields.get("st") == 2 \
            and fields.get("id") == 4:
        v2bad_seen = True
    if v2bad_seen and direction == "rx" and ftype == "HELLO" \
            and fields.get("st") == 2 and fields.get("slot") == 0 \
            and fields.get("ver") == 2:
        v2bad_trial_seen = True
    if v2bad_trial_seen and direction == "rx" and ftype == "HELLO" \
            and fields.get("st") == 2 and fields.get("slot") == 1 \
            and fields.get("ver") == 2:
        stop_seen = True
    if direction == "rx" and ftype == "GET" and fields.get("st") == 1 and not cut_a_done:
        off = fields.get("off", 0)
        if off * 100 >= CUT_A_PCT * image_size:
            _cut(HOOK_DRV, 1, "durable-%%d" %% CUT_A_PCT,
                 t_us if t_us is not None else now_us, off)
            cut_a_done = True
    if direction == "rx" and ftype == "RESULT" and fields.get("st") == 3 \
            and fields.get("code") == 0 and not cut_c_done and cut_c_at is None:
        if CUT_C_DELAY_US == 0:
            _cut(HOOK_DRV, 3, "commit", t_us if t_us is not None else now_us)
            cut_c_done = True
        else:
            cut_c_at = (t_us if t_us is not None else now_us) + CUT_C_DELAY_US
    if REFERENCE:
        if direction == "rx" and ftype == "HELLO" and fields.get("st") == 2 \
                and fields.get("slot") == 1 and fields.get("ver") == 2 \
                and not cut_b_done and cut_b_at is None:
            if CUT_B_DELAY_US == 0:
                _cut(HOOK_DRV, 2, "trial", t_us if t_us is not None else now_us)
                cut_b_done = True
            else:
                cut_b_at = (t_us if t_us is not None else now_us) + CUT_B_DELAY_US
    elif not cut_b_done and t_us is not None and t_us >= CUT_B_US:
        _cut(HOOK_DRV, 2, "trial", t_us)
        cut_b_done = True

def run_hook_only():
    global HOOK_DRV, now_us, image_size, cut_a_done, cut_b_done, cut_c_done, cut_b_at, cut_c_at
    HOOK_DRV = StreamWriter(DRV_PATH, False)
    HOOK_DRV.AutoFlush = True
    flw = StreamWriter(FLASH_PATH, False)
    flw.AutoFlush = True
    now_us = 0
    image_size = IMAGE_SIZE
    cut_a_done = False
    cut_b_done = False
    cut_c_done = False
    cut_b_at = None
    cut_c_at = None
    monitor.Parse('emulation RunFor "' + _dur(TOTAL_US) + '"')
    print("WINTER-DRV emulation done now_us=%%d" %% now_us)
    _dump(flw)
    print("WINTER-DRV dump done")
    HOOK_DRV.Close()
    flw.Close()

def winter_run():
    drv = StreamWriter(DRV_PATH, False)
    drv.AutoFlush = True
    flw = StreamWriter(FLASH_PATH, False)
    flw.AutoFlush = True
    hk = FileStream(HOOK_PATH, FileMode.Open, FileAccess.Read, FileShare.ReadWrite)
    pos = 0
    idx = 0
    now_us = 0
    image_size = IMAGE_SIZE
    cut_a_done = False
    cut_b_done = False
    cut_c_done = False
    cut_b_at = None
    cut_c_at = None
    pending_a_off = None
    print("WINTER-DRV start total_us=%%d" %% TOTAL_US)
    while now_us < TOTAL_US:
        delta = STEP_US
        if now_us + delta > TOTAL_US:
            delta = TOTAL_US - now_us
        for due in (cut_b_at, cut_c_at):
            if due is not None and now_us + delta > due:
                delta = due - now_us if due > now_us else 0
        if delta > 0:
            monitor.Parse('emulation RunFor "' + _dur(delta) + '"')
            now_us += delta
        cur = hk.Length
        if cur > pos:
            hk.Seek(pos, System.IO.SeekOrigin.Begin)
            arr = System.Array.CreateInstance(System.Byte, int(cur - pos))
            hk.Read(arr, 0, int(cur - pos))
            pos = cur
            for line in System.Text.Encoding.ASCII.GetString(arr).splitlines():
                GW_LINES.append(line)
        while idx < len(GW_LINES):
            line = GW_LINES[idx]
            idx += 1
            parts = line.split()
            if len(parts) < 5 or parts[0] != "GW" or not parts[1].startswith("t="):
                continue
            direction = parts[2]
            ftype = parts[3]
            fields = {}
            for p in parts[4:]:
                if "=" in p:
                    k, v = p.split("=", 1)
                    try:
                        fields[k] = int(v)
                    except ValueError:
                        fields[k] = v
            if "size" in fields and isinstance(fields["size"], int) and fields["size"] > 0:
                image_size = fields["size"]
            if direction == "rx" and ftype == "GET" and fields.get("st") == 1 and not cut_a_done:
                off = fields.get("off", 0)
                if off * 100 >= CUT_A_PCT * image_size:
                    pending_a_off = off
            if direction == "rx" and ftype == "RESULT" and fields.get("st") == 3 \\
                    and fields.get("code") == 0 and cut_c_at is None:
                if CUT_C_DELAY_US == 0:
                    _cut(drv, 3, "commit", now_us)
                    cut_c_done = True
                else:
                    cut_c_at = now_us + CUT_C_DELAY_US
            if REFERENCE and direction == "rx" and ftype == "HELLO" \\
                    and fields.get("st") == 2 and fields.get("slot") == 1 \\
                    and fields.get("ver") == 2 and not cut_b_done and cut_b_at is None:
                if CUT_B_DELAY_US == 0:
                    _cut(drv, 2, "trial", now_us)
                    cut_b_done = True
                else:
                    cut_b_at = now_us + CUT_B_DELAY_US
        if pending_a_off is not None and not cut_a_done:
            _cut(drv, 1, "durable-%%d" %% CUT_A_PCT, now_us, pending_a_off)
            cut_a_done = True
        if cut_b_at is not None and not cut_b_done and now_us >= cut_b_at:
            _cut(drv, 2, "trial", cut_b_at)
            cut_b_done = True
        if cut_c_at is not None and not cut_c_done and now_us >= cut_c_at:
            _cut(drv, 3, "commit", cut_c_at)
            cut_c_done = True
        if not REFERENCE and not cut_b_done and now_us >= CUT_B_US:
            _cut(drv, 2, "trial", now_us)
            cut_b_done = True
    print("WINTER-DRV emulation done now_us=%%d" %% now_us)
    _dump(flw)
    print("WINTER-DRV dump done")
    drv.Close()
    flw.Close()
    hk.Close()
''' % {
        "drv": drv, "fl": fl, "hook": hook, "total": int(seconds * 1_000_000),
        "step": step, "hook_only": bool(hook_only), "image_size": IMAGE_SIZE,
        "cut_a_pct": cut_a_pct, "cut_b": CUT_B_US, "cut_b_delay": cut_b_delay_us,
        "cut_c_delay": cut_c_delay_us, "reference": reference,
        "boot_addr": BOOT_TIME_ADDR, "boot_magic": BOOT_TIME_MAGIC, "dumps": dumps,
    }

def build_script(gateway: Path, station: Path, image_dir: Path, out_dir: Path,
                 stations: int = 3, seconds: float = SECONDS, quantum: float = QUANTUM_S,
                 serial_execution: bool = True, slice_ms: float = 1.0,
                 hook_only: bool = False, reference: bool = False,
                 cut_a_pct: int = CUT_A_PCT, cut_b_delay_us: int = CUT_B_DELAY_US,
                 cut_c_delay_us: int = CUT_C_DELAY_US, raider: Path | None = None,
                 profile_slice_us: int = 0) -> Resc:
    out_dir.mkdir(parents=True, exist_ok=True)
    script = Resc()
    script.comment(f"SkyPatch winter run: gateway n3, {stations} test stations, "
                   f"{seconds:g} s, cuts and flash dumps")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    script.mach_create("n3")
    script.mach_set("n3")
    script.platform(PLATFORM)
    script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
    script.load_elf(str(gateway))
    for line in load_image_lines(image_dir):
        script.raw(line)
    for line in plan_lines(seconds, reference=reference):
        script.raw(line)
    script.uart_file("usart2", str(out_dir / "n3.log"))
    if reference:
        (out_dir / "ram_a5_128k.bin").write_bytes(b"\xa5" * 131072)
        (out_dir / "ccm_a5_64k.bin").write_bytes(b"\xa5" * 65536)
        (out_dir / "ff_32k.bin").write_bytes(b"\xff" * 32768)
        (out_dir / "ff_128k.bin").write_bytes(b"\xff" * 131072)
    for i in range(stations):
        name = f"n{i}"
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        if reference:
            script.raw(f'macro reset "sysbus LoadELF @{station}; sysbus.nvic Frequency {SYSTICK_HZ}; '
                       f'sysbus LoadBinary @{out_dir / "ram_a5_128k.bin"} 0x20000000; '
                       f'sysbus LoadBinary @{out_dir / "ccm_a5_64k.bin"} 0x10000000"')
        else:
            script.raw(f'macro reset "sysbus LoadELF @{station}; sysbus.nvic Frequency {SYSTICK_HZ}"')
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(station))
        if reference:
            script.raw(f"sysbus LoadBinary @{out_dir / 'ff_32k.bin'} 0x08004000")
            script.raw(f"sysbus LoadBinary @{out_dir / 'ff_128k.bin'} 0x08040000")
            script.raw(f"sysbus LoadBinary @{image_dir / 'v1-a.bin'} 0x08020000")
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {i + 1}")
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    if raider is not None:
        script.mach_create("n4")
        script.mach_set("n4")
        script.platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(raider))
        for name, addr in zip(RAIDER_IMAGES, RAIDER_IMG_ADDRS):
            path = image_dir / f"{name}.bin"
            if not path.is_file():
                raise SystemExit(f"missing raider image {path}")
            script.raw(f"sysbus LoadBinary @{path.resolve()} 0x{addr:08X}")
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {RAIDER_ROLE}")
        script.uart_file("usart2", str(out_dir / "n4.log"))
    conns = [("n3", "usart3")] + [(f"n{i}", "usart3") for i in range(stations)]
    if raider is not None:
        conns.append(("n4", "usart3"))
    script.uart_hub("radio", conns)
    script.raw("logLevel 3")
    script.quantum(quantum)
    if serial_execution:
        script.serial_execution()
    script.raw('set winter_driver """')
    script.raw(driver_script(out_dir, seconds, slice_ms, hook_only, reference,
                             cut_a_pct, cut_b_delay_us, cut_c_delay_us).rstrip("\n"))
    script.raw('"""')
    script.raw("python $winter_driver")
    script.mach_set("n3")
    if hook_only:
        machines = 3 + 1 + (1 if raider is not None else 0)
        (out_dir / "sp_hook.py").write_text(
            hook_module_source(seconds, reference, cut_a_pct, cut_b_delay_us, cut_c_delay_us,
                               profile_slice_us, machines))
        script.raw(f'python "import sys; sys.path.insert(0, {str(out_dir)!r})"')
        script.raw('python "import sp_hook"')
        script.raw('sysbus.usart2 AddLineHook "GW t=" "import sp_hook; sp_hook.hook_line(line)"')
        if profile_slice_us > 0:
            script.raw('python "sp_hook.run(monitor, %r, %r, %r)"' % (
                str((out_dir / "driver.log").resolve()), str((out_dir / "flash.txt").resolve()),
                str((out_dir / "profile.txt").resolve())))
        else:
            script.raw('python "sp_hook.run(monitor, %r, %r)"' % (
                str((out_dir / "driver.log").resolve()), str((out_dir / "flash.txt").resolve())))
    else:
        hook_path = str((out_dir / "hook.log").resolve())
        hook_code = "f = open(%r, 'a'); f.write(line.rstrip() + chr(10)); f.close()" % hook_path
        script.raw(f'sysbus.usart2 AddLineHook "GW t=" "{hook_code}"')
        script.raw('python "winter_run()"')
    script.quit()
    return script


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--station", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--stations", type=int, default=3, choices=(1, 2, 3))
    ap.add_argument("--seconds", type=float, default=SECONDS)
    ap.add_argument("--slice-ms", type=float, default=1.0,
                    help="emulation slice for the sliced driver (default 1 ms)")
    ap.add_argument("--hook-only", action="store_true",
                    help="no emulation slicing: cuts from the gateway UART line hook alone")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--reference", action="store_true",
                    help="reference stations (bootloader ELF + v1-a slot image) and reference cuts")
    ap.add_argument("--raider", type=Path, default=None,
                    help="raider firmware ELF (n4 on the radio hub, sp11)")
    args = ap.parse_args()
    cut_a_pct, cut_b_delay_us, cut_c_delay_us = cut_params()
    if args.seconds <= 0:
        ap.error("--seconds must be positive")
    for name, path in (("--gateway", args.gateway), ("--station", args.station)):
        if not path.is_file():
            ap.error(f"{name}: no ELF at {path}")
    if args.raider is not None and not args.raider.is_file():
        ap.error(f"--raider: no ELF at {args.raider}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir.resolve()
    for name in ("driver.log", "flash.txt", "hook.log"):
        (out / name).write_text("")
    try:
        profile_slice_us = int(float(os.environ.get("WINTER_PROFILE_S", "0")) * 1_000_000)
    except ValueError:
        raise SystemExit("WINTER_PROFILE_S must be a number of seconds")
    script = build_script(args.gateway.resolve(), args.station.resolve(), args.images.resolve(),
                          out, args.stations, args.seconds, slice_ms=args.slice_ms,
                          hook_only=args.hook_only, reference=args.reference,
                          cut_a_pct=cut_a_pct, cut_b_delay_us=cut_b_delay_us,
                          cut_c_delay_us=cut_c_delay_us,
                          raider=args.raider.resolve() if args.raider is not None else None,
                          profile_slice_us=profile_slice_us)
    path = script.write(out / "winter.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
