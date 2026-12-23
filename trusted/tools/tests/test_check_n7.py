"""check_n7.py: one passing and one failing synthetic excerpt per line (task qn-02).

    python3 -m pytest -q tools/tests

The synthetic run uses origin 0 ms, so F5 skips superframes 15..19 (3.0..3.8 s); it runs 5 s.
S2 sends HEARTBEATs in sf 0 (22 ms) and sf 10 (2.022 s); S4's first PICK is in sf 12
(2.423 s, not intact), its retransmission in sf 13 (2.623 s, intact). Each beacon's ACK
bitmap follows the rule: bit k = an intact frame of station k in slot k of the previous
superframe.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_n7.py"

ORIGIN_MS = 0
SECONDS = 5.0
SKIP_SF = list(range(15, 20))
PICK_SF, PICK_T = 12, 2_423_000
RETX_T = 2_623_000
HEARTBEATS = [(0, 22_000), (2_000_000, 2_022_000)]
# expected ACK bitmap per beacon superframe: sf 1 acks sf 0 (S2 HB, bit 2); sf 13 acks sf 12
# (S4 PICK not intact -> 0); sf 14 acks sf 13 (S4 retx intact, bit 4); sf 15 is skipped by
# F5; sf 20 acks sf 19 (nothing) -> 0.
# expected ACK bitmap per beacon superframe: sf 1 acks sf 0 (S2 HB at 22 ms, bit 2); sf 11
# acks sf 10 (S2 HB at 2.022 s, bit 2); sf 13 acks sf 12 (S4 PICK not intact -> 0); sf 14 acks
# sf 13 (S4 retx intact, bit 4); sf 15..19 skipped by F5; sf 20 acks sf 19 (nothing) -> 0.
ACKS = {1: 0x04, 11: 0x04, 14: 0x10}


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_n7", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_n7"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CH = _load()


def truth(**kw: Any) -> Any:
    return CH.Truth(origin_ms=kw.get("origin_ms", ORIGIN_MS), f4=kw.get("f4", True),
                    f5=kw.get("f5", True), seconds=kw.get("seconds", SECONDS))


def beacon(t_us: int, sf: int, ack: int) -> str:
    return (f"N7 t={t_us} tx type=BEACON src=0 seq={sf & 0xFF} len=10 crc=ok slot=0 "
            f"off_us=0 air_us=10420 ack=0x{ack:02x} sf={sf}")


def station(t_us: int, type_: str, src: int, seq: int, crc: str = "ok", length: int = 13,
            extra: str = "") -> str:
    return (f"N7 t={t_us} rx type={type_} src={src} seq={seq} len={length} crc={crc} "
            f"slot={src} off_us={t_us % 20_000} air_us={length * 1042}{extra}")


def heartbeat(t_us: int, src: int, hb_t: int) -> str:
    return station(t_us, "HEARTBEAT", src, 0, length=13, extra=f" hb_t={hb_t} status=0x03")


def good_log() -> list[str]:
    lines: list[str] = []
    for sf in range(0, 25):
        if sf not in SKIP_SF:
            lines.append(beacon(sf * 200_000, sf, ACKS.get(sf, 0)))
    for sf_start, hb_t in HEARTBEATS:
        # station frames start 2 ms into their slot: S2's slot is 20..40 ms after sf start
        lines.append(heartbeat(sf_start + 22_000, 2, hb_t))
    lines.append(f"N7 t={PICK_T} fault F4 slot=4 reply=noise n=6 bytes=0a1b2c3d4e5f")
    lines.append(station(PICK_T, "PICK", 4, 4, crc="bad", length=13))
    lines.append(station(RETX_T, "PICK", 4, 4, crc="ok", length=13))
    for sf in SKIP_SF:
        lines.append(f"N7 t={sf * 200_000} fault F5 skip sf={sf}")
    return lines


def parse(lines: list[str], tmp_path: Path) -> Any:
    p = tmp_path / "n7.log"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return CH.parse_log(p)


def results(lines: list[str], tmp_path: Path, **tkw: Any) -> dict[str, tuple[bool, str]]:
    log = parse(lines, tmp_path)
    return {name: (ok, detail) for name, ok, detail in CH.run(log, truth(**tkw))}


def test_clean_run_passes_every_line(tmp_path: Path) -> None:
    res = results(good_log(), tmp_path)
    for name in ("beacons", "f4", "f5", "sniffer"):
        ok, detail = res[name]
        assert ok, f"{name}: {detail}"


def test_beacon_off_grid_fails(tmp_path: Path) -> None:
    lines = [line.replace("N7 t=200000 tx type=BEACON", "N7 t=200500 tx type=BEACON")
             for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["beacons"][0]
    assert "grid" in res["beacons"][1]


def test_beacon_gap_fails(tmp_path: Path) -> None:
    lines = [line for line in good_log() if not line.startswith("N7 t=0 tx type=BEACON")]
    res = results(lines, tmp_path)
    assert not res["beacons"][0]


def test_beacon_ack_mismatch_fails(tmp_path: Path) -> None:
    lines = [line.replace("ack=0x04 sf=1", "ack=0x00 sf=1") for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["beacons"][0]
    assert "ack=" in res["beacons"][1]


def test_beacon_missing_after_f5_fails(tmp_path: Path) -> None:
    lines = [line for line in good_log() if not line.startswith("N7 t=4000000 tx")]
    res = results(lines, tmp_path, f5=False)
    assert not res["beacons"][0]


def test_f4_first_pick_intact_fails(tmp_path: Path) -> None:
    lines = [line.replace(f"t={PICK_T} rx type=PICK src=4 seq=4 len=13 crc=bad",
                          f"t={PICK_T} rx type=PICK src=4 seq=4 len=13 crc=ok")
             for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["f4"][0]
    assert "intact" in res["f4"][1]


def test_f4_ack_bit_set_in_next_beacon_fails(tmp_path: Path) -> None:
    lines = [line.replace("ack=0x00 sf=13", "ack=0x10 sf=13") for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["f4"][0] or not res["beacons"][0]
    assert "bit 4" in res["f4"][1]


def test_f4_retransmission_missing_fails(tmp_path: Path) -> None:
    lines = [line for line in good_log() if f"t={RETX_T} rx" not in line]
    res = results(lines, tmp_path)
    assert not res["f4"][0]
    assert "retransmission" in res["f4"][1]


def test_f4_retransmission_in_wrong_superframe_fails(tmp_path: Path) -> None:
    lines = [line.replace(f"N7 t={RETX_T} rx type=PICK", f"N7 t={RETX_T + 200_000} rx type=PICK")
             for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["f4"][0]


def test_f4_fault_line_missing_fails(tmp_path: Path) -> None:
    lines = [line for line in good_log() if "fault F4" not in line]
    res = results(lines, tmp_path)
    assert not res["f4"][0]
    assert "fault F4" in res["f4"][1]


def test_f4_off_clean_passes(tmp_path: Path) -> None:
    lines = [line for line in good_log() if "fault F4" not in line and f"t={RETX_T} rx" not in line]
    lines = [line.replace(f"t={PICK_T} rx type=PICK src=4 seq=4 len=13 crc=bad",
                          f"t={PICK_T} rx type=PICK src=4 seq=4 len=13 crc=ok") for line in lines]
    res = results(lines, tmp_path, f4=False)
    assert res["f4"][0], res["f4"][1]


def test_f5_one_extra_skip_fails(tmp_path: Path) -> None:
    lines = good_log() + ["N7 t=4000000 fault F5 skip sf=20"]
    res = results(lines, tmp_path)
    assert not res["f5"][0]
    assert "skip lines" in res["f5"][1]


def test_f5_beacon_sent_in_window_fails(tmp_path: Path) -> None:
    lines = good_log() + [beacon(3_000_000, 15, 0)]
    res = results(lines, tmp_path)
    assert not res["f5"][0]


def test_f5_window_shifted_fails(tmp_path: Path) -> None:
    lines = [line.replace("skip sf=15", "skip sf=14") for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["f5"][0]


def test_sniffer_wrong_slot_fails(tmp_path: Path) -> None:
    lines = [line.replace("rx type=HEARTBEAT src=2 seq=0 len=13 crc=ok slot=2",
                          "rx type=HEARTBEAT src=2 seq=0 len=13 crc=ok slot=3")
             for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["sniffer"][0]
    assert "slot=3" in res["sniffer"][1]


def test_sniffer_air_time_fails(tmp_path: Path) -> None:
    lines = [line.replace("air_us=13546", "air_us=1000") for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["sniffer"][0]
    assert "air_us" in res["sniffer"][1]


def test_sniffer_heartbeat_error_fails(tmp_path: Path) -> None:
    lines = [line.replace("hb_t=2022000", "hb_t=2025000") for line in good_log()]
    res = results(lines, tmp_path)
    assert not res["sniffer"][0]
    assert "error" in res["sniffer"][1]


def test_sniffer_no_s4_frames_fails(tmp_path: Path) -> None:
    lines = [line for line in good_log() if "src=4" not in line]
    res = results(lines, tmp_path)
    assert not res["sniffer"][0]


def test_truth_from_quake_gen_uses_origin(tmp_path: Path) -> None:
    t = tmp_path / "truth.json"
    t.write_text(json.dumps({"event": {"origin_s": 20.0}, "seconds": 72}), encoding="utf-8")
    tr = CH.load_truth(t)
    assert tr.origin_ms == 20_000 and tr.f4 and tr.f5
    assert CH.f5_first_sf(tr) == 115  # ceil((20.0 s + 3.0 s) / 0.2 s)


def test_cli_pass_and_fail(tmp_path: Path) -> None:
    tf = tmp_path / "truth.json"
    tf.write_text(json.dumps({"origin_ms": ORIGIN_MS, "f4": True, "f5": True,
                              "seconds": SECONDS}), encoding="utf-8")
    good = tmp_path / "good.log"
    good.write_text("\n".join(good_log()) + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), str(good), str(tf)], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(f"{name}: PASS" in r.stdout for name in ("beacons", "f4", "f5", "sniffer"))
    bad = tmp_path / "bad.log"
    bad.write_text("\n".join(good_log() + ["N7 t=4000000 fault F5 skip sf=20"]) + "\n",
                   encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), str(bad), str(tf)], capture_output=True,
                       text=True)
    assert r.returncode == 1
    assert "f5: FAIL" in r.stdout