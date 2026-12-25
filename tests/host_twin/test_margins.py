"""docs/margins.json is written from logs: every check is in it and the margins follow the contract."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import host_twin
import margins
from test_mutations import all_checks


def test_every_check_has_a_margin_or_is_named_as_not_numeric() -> None:
    assert {row.check for row in margins.ROWS} | set(margins.NOT_NUMERIC) == all_checks()
    assert not {row.check for row in margins.ROWS} & set(margins.NOT_NUMERIC)


def test_margins_of_flown_reference_runs_keep_a_quarter(tmp_path: Path) -> None:
    bench = host_twin.Bench()
    try:
        plc = bench.plc(host_twin.ROOT / "reference/firmware")
        for seed in (1, 288545019, 47936370):
            bench.run(plc, tmp_path / f"batch/reference@s{seed}/logs", **host_twin.seeded(seed))
    finally:
        bench.close()
    out = tmp_path / "margins.json"
    subprocess.run([sys.executable, str(HERE / "margins.py"), "--image", "twin", "--commit", "none", "--level", "1",
                    str(tmp_path / "batch"), "-o", str(out)], check=True, stdout=subprocess.DEVNULL)
    data = json.loads(out.read_text())
    assert data["schema"] == "lab.margins/1" and len(data["margins"]) == len(margins.ROWS)
    for row in data["margins"]:
        room = row["limit"] - row["worst"] if row["sense"] == "max" else row["worst"] - row["limit"]
        assert abs(row["margin"] - room / row.get("scale", abs(row["limit"]))) < 0.002, row
        assert row["draws"] == 3 and row["margin"] >= 0.25, row
