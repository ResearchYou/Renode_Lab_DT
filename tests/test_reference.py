"""The level 2 reference: its broadcast rest and the place its two sides live in the twin."""
from __future__ import annotations

import re
import shutil

import cg06_flight
import twin_run

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def reference_tree(tmp_path):
    tree = tmp_path / "reference-l2"
    shutil.copytree(ROOT / "accepted" / "l2_poll" / "src", tree / "src")
    shutil.copyfile(ROOT / "reference" / "level2" / "src" / "gateway.c", tree / "src" / "gateway.c")
    return tree


def test_the_level_2_reference_broadcast_rest_is_150_ms():
    text = (ROOT / "reference" / "level2" / "src" / "gateway.c").read_text()
    match = re.search(r"#define BCAST_REST_US (\d+)", text)
    assert match and int(match[1]) == 150000
    assert "middle of 100 to 200" in text or "middle of the" in text


def test_the_level_2_reference_keeps_the_bus_quiet_after_a_broadcast_in_the_twin(tmp_path):
    binary = twin_run.build(reference_tree(tmp_path), tmp_path / "build")
    out = tmp_path / "s1"
    assert twin_run.run(binary, 1, 2, out) == []
    value = cg06_flight.margins_of(out, 1, 2)["R20"]["worst"]
    assert value is not None and 145000 <= value <= 165000, value
