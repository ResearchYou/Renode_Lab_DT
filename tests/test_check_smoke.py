"""check_smoke.py counts what a log holds."""
import check_smoke
from trusted.model import cg_plan as p


def test_log_lines_and_counts():
    plan = p.draw(1, 1)
    op = next(o for o in plan.ops["scada"] if o.event == "mixed")
    n = op.adus[0].n
    text = f"100 TX n={n} adus=1 ev=mixed conn=1 part=1/1 sent=12 errno=0 hex=00\n150 RX n={n} ev=mixed hex=00\n*** junk\n"
    log = check_smoke.parse_log(text)
    assert [k for _, k, _ in log] == ["TX", "RX"] and check_smoke.sent_numbers(log) == {n}
    logs = {"scada": log, "panel": [], "fridge": check_smoke.parse_log(f"120 REQ txn=1 rule={n} unit=2"), "rack": []}
    row = next(r for r in check_smoke.event_table(plan, logs) if r[0] == "mixed")
    assert row == ("mixed", 26, 1, 1, "1/26")


def test_twin_skew():
    logs = {c: check_smoke.parse_log(f"{t} TX n=1 adus=1 ev=twin") for c, t in (("scada", 8000064), ("panel", 8000564))}
    assert check_smoke.twin_skew(logs) == [500]


def test_tcp_frames():
    ip = bytes([0x45, 0, 0, 40 + 3, 0, 0, 0, 0, 64, 6, 0, 0, 10, 0, 0, 11, 10, 0, 0, 2])
    tcp = bytes([0, 1, 1, 246, 0, 0, 0, 0, 0, 0, 0, 0, 0x50, 0x18, 1, 0, 0, 0, 0, 0])
    frame = bytes.fromhex("020000000002020000000011") + b"\x08\x00" + ip + tcp + b"abc"
    got = check_smoke.tcp_frames(f"5 len={len(frame)} {frame.hex()}\n")
    assert got == [{"t": 5, "src": "020000000011", "dst": "020000000002", "flags": "A", "payload": 3}]
