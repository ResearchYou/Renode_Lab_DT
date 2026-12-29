"""Every serial link of PressGuard has two stations, so no two transmitters can meet on a wire."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
pytest.importorskip("labkit")


def hubs(tmp_path: Path, generator: str, *extra: str) -> dict[str, list[str]]:
    elf = tmp_path / "x.elf"
    elf.write_bytes(b"")
    args = ["--plant", elf, "--fake", elf, *extra, "--out-dir", tmp_path]
    r = subprocess.run([sys.executable, TOOLS / generator, *map(str, args)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    found: dict[str, list[str]] = {}
    machine = ""
    for line in Path(r.stdout.strip().splitlines()[-1]).read_text().splitlines():
        if m := re.match(r'mach set "(\w+)"', line):
            machine = m[1]
        elif m := re.match(r"connector Connect sysbus\.(\w+) (\w+)", line):
            if m[1] != "usart2":
                found.setdefault(m[2], []).append(f"{machine}.{m[1]}")
    return found


@pytest.mark.parametrize("segment", ["P", "E", "N", "plant"])
def test_no_hub_has_more_than_two_stations(tmp_path: Path, segment: str) -> None:
    elf = str(tmp_path / "x.elf")
    generator, extra = {
        "P": ("gen_resc_hmi.py", ["--hmi", elf, "--seed", "3"]),
        "E": ("gen_resc_hmi.py", ["--hmi", elf, "--seed", "3", "--no-hmi"]),
        "N": ("gen_resc_net.py", ["--net", elf, "--hmi", elf, "--seed", "3"]),
        "plant": ("gen_resc_plant.py", []),
    }[segment]
    found = hubs(tmp_path, generator, *extra)
    assert found and all(len(ends) == 2 for ends in found.values()), found
    if segment != "plant":
        for channel in ("n0", "n1"):
            mine = sorted(end for ends in found.values() for end in ends if end.startswith(channel + "."))
            assert mine == [f"{channel}.usart1", f"{channel}.usart3"], found
