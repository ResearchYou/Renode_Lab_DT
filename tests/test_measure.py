"""measure.py reads reader.log files: calibration, M1, M2, M3, M4, M5, M6."""
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import measure  # noqa: E402

DATA = Path(__file__).parent / "data"


def test_calib_spacing_and_first_read():
    lines = [
        "100 STAMP",
        "300 TX 7e", "560 TX 44", "820 TX 7e",
        "1000 READ 0900 5 900",
        "1013 RX 7e",
    ]
    c = measure.calib(lines)
    assert c["tx_spacing"] == 260 and c["tx_min"] == 260 and c["tx_max"] == 260
    assert c["first_read"][0] == 1000
    assert c["first_rx"][0] == 1013
    assert c["diff"] == 13


def test_calib_on_flown_excerpt():
    with gzip.open(DATA / "l1s1-excerpt.reader.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    c = measure.calib(lines)
    assert c["tx_spacing"] == 260
    assert c["first_read"][0] == 550468
    assert c["first_rx"][0] == 550482
    assert c["diff"] == 14


def test_m1_bursts_order_duration_and_gap():
    lines = ["100000 STAMP"]
    for i, b in enumerate((0, 1, 2)):
        lines.append(f"{1000 + [0, 1, 5][i]} RX {b:02x}")
    for i, b in enumerate((0, 1, 2, 3)):
        lines.append(f"{600000 + i} RX {b:02x}")
    runs = measure.m1(lines)
    assert len(runs) == 2
    assert runs[0]["bytes"] == 3 and runs[0]["in_order"]
    assert runs[0]["duration_us"] == 5 and runs[0]["max_gap_us"] == 4
    assert runs[1]["bytes"] == 4
    bad = measure.m1(["1000 RX 00", "1001 RX 02", "1002 RX 01"])
    assert not bad[0]["in_order"]


def test_m2_reads_console_and_last_frame(tmp_path):
    log = tmp_path / "reader.log"
    log.write_text("\n".join([
        "200000 TX 7e", "200260 TX 44", "200520 TX 01", "200780 TX 00",
        "201040 TX 00", "201300 TX 7e",
        "200260 TX 7e", "200520 TX 44", "200780 TX 01", "201040 TX 00",
        "201300 TX 00", "201560 TX 7e",
        "300000 RX 7e", "300001 RX 44", "300002 RX 00", "300003 RX 00",
        "300004 RX 00", "300005 RX 03", "300006 RX e6", "300007 RX 00",
        "300008 RX 00", "300009 RX 7e",
        "400000 END",
    ]) + "\n", encoding="ascii")
    console = tmp_path / "console.log"
    console.write_text("M2 COUNT 998 LOST 2\n", encoding="ascii")
    r = measure.m2(log, console)
    assert r["tx_frames"] == 2
    assert r["count"] == 998 and r["lost"] == 2
    assert r["last_frame"]["count"] == 998
    assert r["console_line"] == "M2 COUNT 998 LOST 2"


def test_m3_read_to_first_rx():
    rows = measure.m3([
        "1000 READ 0900 5 900", "1001 EV step 0 read",
        "4000 RX 7e",
        "5000 READ 1900 6 900", "5010 TX 00", "12000 RX 7e",
    ])
    assert [r["diff_us"] for r in rows] == [3000, 7000]
    assert rows[0]["n"] == 900 and rows[0]["reg"] == "0900"


def test_m5_step_time_against_limit(tmp_path):
    d = tmp_path / "r"
    d.mkdir()
    (d / "plan.txt").write_text("\n".join([
        "MLPLAN 1", "end 5000",
        "step 0 read gap=0 limit=1000 reg=1 n=4 serial=1 split=0 quiet=0",
        "step 1 noise gap=100 limit=1000 reg=1 cut=2 what=cut",
    ]) + "\n", encoding="ascii")
    (d / "reader.log").write_text("\n".join([
        "500 EV step 0 read", "1200 EV step 1 noise", "5000 END",
    ]) + "\n", encoding="ascii")
    rows = measure.m5(d)
    assert rows[0]["i"] == 0 and rows[0]["took"] == 600
    assert abs(rows[0]["share"] - 0.6) < 1e-9
    assert rows[1]["last"] and rows[1]["share"] is None


def test_m4_summary_groups_and_median(tmp_path):
    for label, wall, user, sys_, rss in (
        ("l1s1-plain", 6.0, 9.0, 1.0, 700),
        ("l1s2-plain", 7.0, 10.0, 1.0, 710),
        ("l1s3-plain", 8.0, 11.0, 1.0, 720),
        ("spin-l2s1", 100.0, 150.0, 5.0, 800),
    ):
        d = tmp_path / label
        d.mkdir()
        (d / "time.txt").write_text(
            f"wall={wall} user={user} sys={sys_} maxrss_kb={rss}\n", encoding="ascii")
    r = measure.m4([tmp_path])
    l1 = r["summary"]["plain-L1"]
    assert l1["n"] == 3
    assert l1["wall_s"] == {"min": 6.0, "median": 7.0, "max": 8.0}
    assert r["summary"]["spin"]["proc_s"]["max"] == 155.0


def test_m6_first_differing_line(tmp_path):
    a = tmp_path / "a.log"
    b = tmp_path / "b.log"
    a.write_text("1 STAMP\n2 TX 7e\n3 RX 00\n", encoding="ascii")
    b.write_text("1 STAMP\n2 TX 7e\n3 RX 01\n", encoding="ascii")
    r = measure.m6(a, b)
    assert not r["same"] and r["line"] == 3
    b.write_text(a.read_text(encoding="ascii"), encoding="ascii")
    assert measure.m6(a, b)["same"]