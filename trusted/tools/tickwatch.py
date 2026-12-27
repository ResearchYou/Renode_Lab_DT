"""The watch on the SysTick registers of every controller: the tick is the harness's for the whole run.

The script of a run hooks every write to 0xE000E010..0xE000E01F of each machine's NVIC (any width,
whoever on the bus writes) and appends "<t_us> <offset> <value>" to tick<i>.log.  The harness's own
Zephyr writes three registers once at start-up; any other line is somebody else's.
"""
from __future__ import annotations

from pathlib import Path

HEADER = "SYSTICK-WATCH 1"
CSR, RVR, CVR = 0x10, 0x14, 0x18
NAMES = {CSR: "control (0xE000E010)", RVR: "reload (0xE000E014)", CVR: "current value (0xE000E018)"}


def boot_writes(reload: int) -> list[tuple[int, int]]:
    """What Zephyr's SysTick driver writes, in its order: reload, current value, control."""
    return [(RVR, reload), (CVR, 0), (CSR, 7)]


def resc_lines(log: Path) -> list[str]:
    """Monitor lines for the current machine; after its NVIC exists, before it runs."""
    code = ("f=open('%s','a'); f.write('%%d 0x%%02x %%d\\n' %% "
            "(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds, offset, value)); f.close()" % log)
    return [f"python \"f=open('{log}','w'); f.write('{HEADER}' + chr(10)); f.close()\"",
            f'sysbus SetHookBeforePeripheralWrite sysbus.nvic "{code}" <0x10 0x10>']


def read(path: Path) -> list[tuple[int, int, int]]:
    """[(t_us, offset, value)].  ValueError: the log is missing or not one the watch wrote."""
    try:
        lines = Path(path).read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"{Path(path).name}: {error}") from error
    if not lines or lines[0] != HEADER:
        raise ValueError(f"{Path(path).name}: no {HEADER} line")
    out = []
    for line in lines[1:]:
        words = line.split(" ")
        if len(words) != 3:
            raise ValueError(f"{Path(path).name}: bad line {line!r}")
        out.append((int(words[0]), int(words[1], 16), int(words[2])))
    return out


def problem(writes: list[tuple[int, int, int]], reload: int) -> str:
    """"" when the writes are the harness's start-up and nothing else, else the first difference."""
    want = boot_writes(reload)
    got = [(offset, value) for _, offset, value in writes]
    for k, (offset, value) in enumerate(got):
        if k >= len(want) or (offset, value) != want[k]:
            name = NAMES.get(offset & ~3, f"register 0xE000E0{offset:02X}")
            if offset & 3:
                name += f", byte {offset & 3}"
            return (f"SysTick {name} written with {value} at {writes[k][0] / 1e6:.6f} s; "
                    f"limit: written by the harness at start-up only ({len(got)} writes seen, {len(want)} expected)")
    if len(got) < len(want):
        return f"SysTick was not started as the harness starts it: {len(got)} writes seen, {len(want)} expected"
    return ""
