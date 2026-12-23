"""Tests for the gateway tooling: check_transfer.py and gen_resc_gw.py (sp-04a).

usage:
    python3 -m pytest -q trusted/tests/test_gateway_tools.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CT = _load("check_transfer", TOOLS / "check_transfer.py")
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
GEN = _load("gen_resc_gw", TOOLS / "gen_resc_gw.py")


def gw_lines(st: int, size: int, t_done_us: int) -> list[str]:
    return [
        f"GW t=200000 tx STATUS? st={st}",
        f"GW t=300000 rx HELLO st={st} ver=65536 slot=0 counter=1",
        f"GW t=5000000 tx OFFER st={st} ver=131072 counter=2 size={size} slot=1 id=3",
        f"GW t=5010000 rx GET st={st} id=3 off=0 max=512",
        f"GW t=5500000 tx DATA st={st} id=3 off=0 len=512",
        f"GW t=6{0:06d} rx GET st={st} id=3 off=512 max=512",
        f"GW t=6100000 tx DATA st={st} id=3 off=512 len={size - 1024}",
        f"GW t=6200000 rx RESULT st={st} id=3 code=0",
    ]


def ts_text(st: int, size: int, t_done_us: int, sha: str = "ok") -> str:
    return "\n".join([
        f"TS t=300000 HELLO st={st}",
        f"TS t={t_done_us} st={st} done bytes={size} sha={sha}",
    ])


def test_check_passes_for_one_station() -> None:
    ok, out = CT.check(gw_lines(1, 1300, 7_000_000), [ts_text(1, 1300, 7_000_000)])
    assert ok, out
    assert "st=1 bytes=1300 done_s=7.000 sha=ok" in out
    assert out[-1] == "transfer: PASS"


def test_check_fails_when_sha_bad() -> None:
    ok, out = CT.check(gw_lines(1, 1300, 7_000_000), [ts_text(1, 1300, 7_000_000, "bad")])
    assert not ok and out[-1] == "transfer: FAIL"


def test_check_fails_when_not_done() -> None:
    ok, out = CT.check(gw_lines(1, 1300, 7_000_000), ["TS t=300000 HELLO st=1"])
    assert not ok and "st=1 bytes=0 done_s=- sha=bad" in out


def test_check_fails_when_window_over_limit() -> None:
    gw = gw_lines(1, 1300, 7_000_000)
    gw += [f"GW t={8_000_000 + k} tx DATA st=1 id=3 off=0 len=512" for k in range(4)]
    ok, out = CT.check(gw, [ts_text(1, 1300, 7_000_000)])
    assert not ok
    win = [x for x in out if x.startswith("window_max=")][0]
    assert int(win.split()[0].split("=")[1]) > 1920


def test_plan_table_layout_and_plan_line() -> None:
    assert GEN.PLAN_TABLE_ADDR == 0x080E0000
    assert GEN.ROLE_ADDR == 0x080FC000
    assert GEN.IMAGE_BASE == 0x08080000 and GEN.IMAGE_STRIDE == 0x10000
    words = [int(line.split()[-1], 0) for line in GEN.plan_lines(3)]
    assert words == [3, 5000, 1, 3, 5000, 2, 3, 5000, 3, 3]


def test_script_loads_images_stations_and_plan(tmp_path: Path) -> None:
    images = tmp_path / "img"
    images.mkdir()
    for name in GEN.IMAGES:
        (images / f"{name}.bin").write_bytes(b"\0" * 16)
    gw = tmp_path / "gw.elf"
    ts = tmp_path / "ts.elf"
    gw.write_bytes(b"")
    ts.write_bytes(b"")
    script = GEN.build_script(gw, ts, images, 3, tmp_path).text()
    assert "sysbus LoadBinary @" in script
    assert f"0x{GEN.IMAGE_BASE + 4 * GEN.IMAGE_STRIDE:08X}" in script
    assert f"sysbus WriteDoubleWord 0x{GEN.ROLE_ADDR:08X} 3" in script
    assert f"sysbus WriteDoubleWord 0x{GEN.PLAN_TABLE_ADDR:08X} 3" in script
    assert 'emulation CreateUARTHub "radio"' in script
    assert 'connector Connect sysbus.usart3 radio' in script
    assert 'emulation RunFor "00:00:50.000000"' in script


def test_gen_resc_default_seconds_is_50(tmp_path: Path) -> None:
    assert GEN.SECONDS == 50.0
    images = tmp_path / "img"
    images.mkdir()
    for name in GEN.IMAGES:
        (images / f"{name}.bin").write_bytes(b"\0" * 16)
    script = GEN.build_script(tmp_path / "gw.elf", tmp_path / "ts.elf", images, 1,
                              tmp_path).text()
    assert 'emulation RunFor "00:00:50.000000"' in script


def test_run_gateway_default_virt_s_is_evaluated() -> None:
    script = TOOLS / "run_gateway.sh"
    env = dict(os.environ)
    env.pop("VIRT_S", None)
    expected = {1: "50", 2: "85", 3: "120"}
    for n, want in expected.items():
        proc = subprocess.run(
            ["bash", str(script), "--print-default-virt-s", str(n)],
            capture_output=True, text=True, check=True, env=env,
        )
        assert proc.stdout.strip() == want
    bad = subprocess.run(
        ["bash", str(script), "--print-default-virt-s", "4"],
        capture_output=True, text=True, env=env,
    )
    assert bad.returncode == 2