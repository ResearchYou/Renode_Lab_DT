"""measure.py reads the probe console and panel.log records and prints the numbers of M1..M5."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import measure  # noqa: E402


def write_run(tmp_path, panel, console, time_txt=None):
    d = tmp_path / "run"
    d.mkdir(parents=True)
    (d / "panel.log").write_text("\n".join(panel) + "\n", encoding="ascii")
    (d / "console.log").write_text("\n".join(console) + "\n", encoding="ascii")
    if time_txt is not None:
        (d / "time.txt").write_text(time_txt, encoding="ascii")
    return d


def test_m1_matches_driven_edges_to_handler_times(tmp_path):
    panel = ["0 S 60 500 200 0 90", "1000 IN 0 1", "2000 IN 0 0"]
    console = ["M1 irq n=2", "M1I 0 1003 1", "M1I 1 2011 0", "M1IEND"]
    d = write_run(tmp_path, panel, console)
    got = measure.m1(d)["irq"]
    assert got["n"] == 2
    assert (got["least"], got["median"], got["most"]) == (3, 7, 11)
    d2 = write_run(tmp_path / "poll", panel,
                   ["M1 poll n=2", "M1P 0 1500 1", "M1P 1 2600 0", "M1PEND"])
    got2 = measure.m1(d2)["poll"]
    assert (got2["least"], got2["median"], got2["most"]) == (500, 550, 600)


def test_m2_checks_all_52_in_order_and_stamps(tmp_path):
    exp = measure.m2_expected()
    panel = ["0 S 60 500 200 0 90"]
    console = ["M2 n=52"]
    for i, (row, col, n, text) in enumerate(exp):
        t = 1000 + i * 10
        panel.append(f"{t} D {row} {col} {n} {text}")
        console.append(f"M2W {i} {t - 2} {t + 3}")
    console.append("M2END")
    d = write_run(tmp_path, panel, console)
    got = measure.m2(d)
    assert got["ordered"] is True
    assert got["before"] == (2, 2, 2)
    assert got["after"] == (-3, -3, -3)
    assert got["duration"] == (5, 5, 5)


def test_m2_reports_missing_or_out_of_order(tmp_path):
    exp = measure.m2_expected()
    panel = ["0 S 60 500 200 0 90"]
    console = ["M2 n=51"]
    for i in range(51):
        row, col, n, text = exp[i]
        panel.append(f"{1000 + i} D {row} {col} {n} {text}")
        console.append(f"M2W {i} {999 + i} {1001 + i}")
    d = write_run(tmp_path, panel, console)
    got = measure.m2(d)
    assert got["ordered"] is False and got["frames"] == 51 and got["writes"] == 51


def test_m4_stamp_minus_firmware_time(tmp_path):
    panel = ["0 S 60 500 200 0 90", "1005 BZ 1", "2005 BZ 0",
             "1006 LAMP 1", "2006 LAMP 0"]
    console = ["M4 n=2", "M4T 0 1000 1002 1003 1004", "M4T 1 2000 2002 2003 2004", "M4END"]
    d = write_run(tmp_path, panel, console)
    got = measure.m4(d)
    assert got["n"] == 2
    assert got["bz_before"] == (5, 5, 5)
    assert got["bz_after"] == (3, 3, 3)
    assert got["lamp_before"] == (3, 3, 3)
    assert got["lamp_after"] == (2, 2, 2)


def test_m5_period_drift_over_two_seconds(tmp_path):
    console = ["M5 variant=REL10000 t0=100 n=200"]
    for i in range(200):
        console.append(f"M5T {i} {100 + (i + 1) * 10500}")
    console.append("M5END")
    d = write_run(tmp_path, ["0 S 60 500 200 0 90"], console)
    got = measure.m5(d)
    assert got["variant"] == "REL10000" and got["n"] == 200
    assert got["period"] == (10500, 10500, 10500)
    assert got["drift"] == 100000


def test_time_txt_and_calib(tmp_path):
    d = write_run(tmp_path, ["0 S 1 2 3 4 5", "7 IN 2 1", "8 IN 2 0", "9 D 0 0 1 X"], [],
                  "wall=8.57 user=12.96 sys=2.18 maxrss_kb=738320\n")
    tt = measure.parse_time_txt(d / "time.txt")
    assert tt["wall"] == 8.57 and round(tt["proc"], 2) == 15.14
    assert tt["maxrss_kb"] == 738320
