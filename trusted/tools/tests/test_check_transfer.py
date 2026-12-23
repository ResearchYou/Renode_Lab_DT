"""check_transfer.py: one passing and one failing synthetic case per rule (sp-04a).

    python3 -m pytest -q trusted/tools/tests/test_check_transfer.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_transfer.py"
SIZE = 1300  # header 1024 + 276 payload: GETs at 0, 512, 1024 (276 bytes)


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_transfer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CT = _load()


def good_gateway(st: int = 1, t0: int = 6_000_000, t_offer: int = 5_000_000,
                 t_first: int = 5_500_000, t_last: int | None = None) -> list[str]:
    """Gateway log of one station; the frames are spread so the 1 s window stays within 1920
    bytes (4 DATA frames * (11 + 5 + 512) = 2112 bytes, so the 4th waits for the 1st to age)."""
    if t_last is None:
        t_last = t0 + 402_000
    lines = [
        f"GW t=200000 tx STATUS? st={st}",
        f"GW t=300000 rx HELLO st={st} ver=65536 slot=0 counter=1",
        f"GW t={t_offer} tx OFFER st={st} ver=131072 counter=2 size={SIZE} slot=1 id=3",
        f"GW t={t_offer + 10000} rx GET st={st} id=3 off=0 max=512",
        f"GW t={t_first} tx DATA st={st} id=3 off=0 len=512",
    ]
    lines.append(f"GW t={t0 + 1000} rx GET st={st} id=3 off=512 max=512")
    lines.append(f"GW t={t0 + 2000} tx DATA st={st} id=3 off=512 len=512")
    lines.append(f"GW t={t_last - 2000} rx GET st={st} id=3 off=1024 max=512")
    lines.append(f"GW t={t_last} tx DATA st={st} id=3 off=1024 len={SIZE - 1024}")
    lines.append(f"GW t={t_last + 398_000} rx RESULT st={st} id=3 code=0")
    return lines


def good_station(st: int = 1, t_done: int = 7_000_000) -> list[str]:
    return [
        f"TS t=300000 HELLO st={st}",
        f"TS t=5010000 GET id=3 off=0 max=512",
        f"TS t={t_done} st={st} done bytes={SIZE} sha=ok",
    ]


def good_station_at(st: int, t_hello: int, t: int) -> list[str]:
    return [
        f"TS t={t_hello} HELLO st={st}",
        f"TS t={t} st={st} done bytes={SIZE} sha=ok",
    ]


def run(gw: list[str], ts: list[list[str]]) -> tuple[bool, str]:
    ok, out = CT.check(gw, ts)
    return ok, "\n".join(out)


def run_with(gw: list[str], ts: list[list[str]], virt_s: int) -> tuple[bool, str]:
    ok, out = CT.check(gw, ts, virt_s)
    return ok, "\n".join(out)


def test_pass() -> None:
    ok, out = run(good_gateway(), [good_station()])
    assert ok, out
    assert "st=1 bytes=1300 done_s=7.000 sha=ok" in out
    assert "window_max=" in out
    assert out.endswith("transfer: PASS")


def test_fail_when_station_not_done() -> None:
    ok, out = run(good_gateway(), [["TS t=300000 HELLO st=1"]])
    assert not ok
    assert "transfer: FAIL" in out


def test_fail_when_sha_bad() -> None:
    ts = good_station()
    ts[-1] = ts[-1].replace("sha=ok", "sha=bad")
    ok, out = run(good_gateway(), [ts])
    assert not ok
    assert "sha=bad" in out


def test_fail_when_data_without_get() -> None:
    gw = good_gateway()
    gw.append("GW t=7600000 tx DATA st=1 id=3 off=2048 len=10")
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "data-without-get" in out


def test_fail_when_data_answers_wrong_offset() -> None:
    gw = good_gateway()
    gw[0]  # keep
    for i, line in enumerate(gw):
        if "tx DATA st=1 id=3 off=512" in line:
            gw[i] = line.replace("off=512", "off=513")
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "data-without-get" in out


def test_fail_when_data_longer_than_max() -> None:
    gw = good_gateway()
    for i, line in enumerate(gw):
        if "tx DATA st=1 id=3 off=0" in line:
            gw[i] = line.replace("len=512", "len=600")
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "data-too-long" in out


def test_fail_when_data_id_mismatch() -> None:
    gw = good_gateway()
    for i, line in enumerate(gw):
        if "tx DATA st=1 id=3 off=0" in line:
            gw[i] = line.replace("id=3", "id=2")
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "data-id-mismatch" in out


def test_fail_when_window_over_1920() -> None:
    gw = good_gateway()
    # 4 DATA frames of 528 bytes in one second: 4 * 528 > 1920.
    for k in range(4):
        gw.append(f"GW t={8_000_000 + k * 1000} tx DATA st=1 id=3 off=0 len=512")
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "window_max=" in out
    line = [x for x in out.splitlines() if x.startswith("window_max=")][0]
    assert int(line.split()[0].split("=")[1]) > 1920


def test_pass_when_window_at_limit() -> None:
    # 4 frames * (11 + 5 + 463) = 4 * 479 = 1916 bytes in 0.6 s; 1920 is the limit. They sit
    # before the station's transfer (which starts at 5.5 s), as at the start of a real run.
    gw = [f"GW t={1_000_000 + k * 200_000} tx DATA st=1 id=3 off=0 len=463" for k in range(4)]
    gw += good_gateway()
    ok, out = run(gw, [good_station()])
    assert ok, out


def test_fail_when_station_aborts() -> None:
    ts = good_station()
    ts.append("TS t=6500000 ABORT st=1 bytes=512")
    ok, out = run(good_gateway(), [ts])
    assert not ok
    assert "abort st=1" in out


def test_fail_when_no_data_for_station() -> None:
    gw = [line for line in good_gateway() if "DATA" not in line and "GET" not in line]
    ok, out = run(gw, [good_station()])
    assert not ok
    assert "no-data st=1" in out


def test_fail_when_transfer_still_running_at_virt_s() -> None:
    ts = ["TS t=300000 HELLO st=1", "TS t=6000000 st=1 done bytes=1300 sha=ok"]
    ok, out = run_with(good_gateway(), [ts], virt_s=5)
    assert not ok
    assert "not-done st=1" in out and "VIRT_S=5" in out
    assert out.endswith("transfer: FAIL")


def test_virt_s_window_ignores_frames_after_the_end() -> None:
    gw = good_gateway()
    gw += [f"GW t={30_000_000 + k * 1000} tx DATA st=1 id=3 off=0 len=512" for k in range(4)]
    w30 = CT.max_window(CT.parse_gateway(gw, 30)[0], 30)
    w31 = CT.max_window(CT.parse_gateway(gw, 31)[0], 31)
    assert w30 < w31 and w31 > 1920
    ok, out = run_with(gw, [good_station()], virt_s=30)
    assert ok, out
    assert "limit=1920 virt_s=30" in out


def test_two_stations_pass() -> None:
    # One radio: the two stations' transfers are staggered so no 1 s window carries both.
    gw = good_gateway(1) + good_gateway(2, t_offer=6_600_000, t_first=6_600_000,
                                         t0=7_100_000, t_last=7_502_000)
    ok, out = run(gw, [good_station(1), good_station_at(2, 300_000, 8_000_000)])
    assert ok, out
    assert "st=1 bytes=1300" in out and "st=2 bytes=1300" in out