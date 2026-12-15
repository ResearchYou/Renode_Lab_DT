"""check_smoke.py against the smoke dump in smoke_ref/.

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests

smoke_ref/ is a passing 20 s smoke dump (n0 the BMU, n1..n4 the CMUs, n5 the PDU stub). Every
test runs one item on a clean copy of it (all items pass), then breaks one thing in a copy and
checks the item, and only that item, fails.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_smoke  # noqa: E402

REF = Path(__file__).resolve().parent / "smoke_ref"
ITEMS = ("addressed", "served", "read_rate", "records", "truth_replay", "hop_hold", "balance")


def load(directory: Path) -> dict[int, list[check_smoke.Event]]:
    return {unit: check_smoke.events(directory / f"n{unit}.log") for unit in (0, 1, 2, 3, 4, 5)}


def run_item(name: str, logs: dict[int, list[check_smoke.Event]]) -> tuple[bool, str]:
    checker = {
        "addressed": check_smoke.check_addressed,
        "served": check_smoke.check_served,
        "read_rate": check_smoke.check_read_rate,
        "records": check_smoke.check_records,
        "truth_replay": check_smoke.check_truth,
        "hop_hold": check_smoke.check_hold,
        "balance": check_smoke.check_balance,
    }[name]
    return checker(logs)


def edit_line(path: Path, predicate, replace) -> None:
    lines = path.read_text().splitlines()
    for i, line in enumerate(lines):
        if predicate(line):
            lines[i] = replace(line)
            path.write_text("\n".join(lines) + "\n")
            return
    raise AssertionError(f"no line to edit in {path.name}")


@pytest.mark.parametrize("item", ITEMS)
def test_smoke_ref_passes(item: str) -> None:
    ok, detail = run_item(item, load(REF))
    assert ok, detail


def test_addressed_fails_when_a_cmu_missed_auto_address(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n2.log", lambda l: l.startswith("RX UP") and " a503010002" in l,
              lambda l: "ADDRESSED")
    ok, detail = run_item("addressed", load(tmp_path / "dump"))
    assert not ok and "n2" in detail


def test_served_fails_without_a_ping_answer(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n0.log", lambda l: l.startswith("RSP cmd=6 addr=3 st=3"), lambda l: "")
    ok, detail = run_item("served", load(tmp_path / "dump"))
    assert not ok and "PING 3" in detail


def test_read_rate_fails_when_a_read_all_is_missing(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log",
              lambda l: l.startswith("RX UP") and " a5020300" in l,
              lambda l: "")
    ok, detail = run_item("read_rate", load(tmp_path / "dump"))
    assert not ok and ("spacing" in detail or "due" in detail)


def test_records_fail_when_a_snap_differs_from_its_record(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n2.log", lambda l: l.startswith("SNAP seq=10 "),
              lambda l: l.replace("tick=", "mv=1 1 1 1 dc=0 0 tick="))
    ok, detail = run_item("records", load(tmp_path / "dump"))
    assert not ok and "seq 10" in detail


def test_truth_replay_fails_when_a_truth_line_is_wrong(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log", lambda l: l.startswith("TRUTH tick=100 "),
              lambda l: "TRUTH tick=100 mv=1 1 1 1 dc=0 0 da=0 v10=0")
    ok, detail = run_item("truth_replay", load(tmp_path / "dump"))
    assert not ok and "tick 100" in detail


def test_hop_hold_fails_when_a_forwarded_frame_is_late(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log",
              lambda l: l.startswith("TX DOWN") and " a5020300" in l,
              lambda l: "TX DOWN t_us=%s a5020300f7af" % (int(l.split()[2].split("=")[1]) + 100))
    ok, detail = run_item("hop_hold", load(tmp_path / "dump"))
    assert not ok and "n1" in detail


def test_balance_fails_when_a_cmu_leaves_the_mask_on(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    p = tmp_path / "dump" / "n3.log"
    lines = p.read_text().splitlines()
    lines = [line for line in lines if not line.startswith("BALANCE state=0")]
    p.write_text("\n".join(lines) + "\n")
    ok, detail = run_item("balance", load(tmp_path / "dump"))
    assert not ok and "n3 never cleared" in detail