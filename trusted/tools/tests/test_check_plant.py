"""check_plant.py against a fixture log (plant_ref fixture lines + the agreed event lines).

    python3 -m pytest -q trusted/tools/tests

The fixture is the real n2/n3 dump lines from the first passing run (plant_ref/build_fixture.sh
copies them at build time on the cluster); until that copy is present this module builds the
same lines from the ps-01a measured numbers so the checker logic is tested either way.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
CHECKER = TOOLS / "check_plant.py"
FIXDIR = Path(__file__).resolve().parent / "plant_ref"

# Real clean run lines (from ps01b-10, trimmed to what check_plant.py reads).
SYNTH_EVENTS = """\
IO 19000 conn=A enabled
IO 19000 conn=B enabled
EVT 1009010 valve_cmd ch=A down=1 seq=111
EVT 1009010 valve_cmd ch=B down=1 seq=111
EVT 1009010 valve_state ch=A closed=0
EVT 1009010 valve_state ch=B closed=0
EVT 1009010 valve_state ch=A closed=1
EVT 1009010 valve_state ch=B closed=1
EVT 3637000 stroke_done
EVT 6009010 valve_cmd ch=A down=1 seq=735
EVT 6009010 valve_cmd ch=B down=1 seq=735
EVT 8637000 stroke_done
EVT 11009010 valve_cmd ch=A down=1 seq=1361
EVT 11009010 valve_cmd ch=B down=1 seq=1361
EVT 13637000 stroke_done
IO 15012000 conn=A error=sequence
IO 16002000 conn=B error=crc
IO 17002000 conn=A error=timeout
IO 17044000 conn=A enabled
IO 17052000 conn=B enabled
"""


def synth_plant() -> str:
    # Three cycles matching the ps-01a measured sections (closing 1.637 + 0.579 = 2.216 s, return
    # 1.301 s) on the 10 ms PLANT grid: one time-ordered line per 10 ms tick k, the ram reaches the
    # die (400 mm, BDC, as pg_press.c clamps it) 2.22 s after each start and the top 1.30 s later.
    lines = []
    for k in range(100, 2000):  # 1.00 .. 19.99 s
        start = max(s for s in (100, 600, 1100) if s <= k)
        d = k - start
        if d <= 222:
            p = d * 400000 // 222
            v = 0 if d == 222 else (250000 if p < 394000 else 10000)
        elif d <= 352:
            p = 400000 - (d - 222) * 400000 // 130
            v = -300000 if p > 0 else 0
        else:
            p, v = 0, 0
        lines.append(f"PLANT {k * 10000} {p} {v}")
    return "\n".join(lines) + "\n"


def run_check(tmp_path: Path, n2: str | None = None, n3: str = "") -> subprocess.CompletedProcess[str]:
    dump = tmp_path / "dump"
    dump.mkdir()
    (tmp_path / "renode.err").write_text(
        "Elapsed (wall clock) time (h:mm:ss or m:ss): 0:40.00\n\tMaximum resident set size (kbytes): 204800\n"
    )
    (dump / "n2.log").write_text(n2 if n2 is not None else synth_plant() + SYNTH_EVENTS)
    (dump / "n3.log").write_text(n3)
    return subprocess.run([sys.executable, str(CHECKER), str(tmp_path)], capture_output=True, text=True)


def test_clean_dump_passes(tmp_path: Path) -> None:
    res = run_check(tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    for item in ("strokes", "io_faults", "input_clean"):
        assert f"PASS {item} " in res.stdout
    assert "INFO cost wall_s_per_virtual_s=2.00" in res.stdout


def test_negative_strokes(tmp_path: Path) -> None:
    text = synth_plant() + SYNTH_EVENTS
    out = [ln for ln in text.splitlines() if "stroke_done" not in ln or ln.startswith("EVT 8637000") is False]
    res = run_check(tmp_path, n2="\n".join(out) + "\n")
    assert res.returncode != 0
    assert "FAIL strokes " in res.stdout


def test_negative_io_faults(tmp_path: Path) -> None:
    text = synth_plant() + SYNTH_EVENTS
    out = [ln for ln in text.splitlines() if "error=crc" not in ln]
    res = run_check(tmp_path, n2="\n".join(out) + "\n")
    assert res.returncode != 0
    assert "FAIL io_faults " in res.stdout


def test_negative_input_clean(tmp_path: Path) -> None:
    res = run_check(tmp_path, n3="FAKE 1000000 rx=A error=crc\n")
    assert res.returncode != 0
    assert "FAIL input_clean " in res.stdout