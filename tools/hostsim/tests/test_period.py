"""The plant sends INPUT every 8 ms, whenever its work loop happens to wake.

The host twin cannot show the old defect (`last_tx_us = now`, which adds every late wake-up to
the period): its sleeps end on time, so this test passes before and after that repair. It was
seen in Renode with a clock per machine (LABKIT_CLOCK=own, mean about 8566 us). The stand-in
channel does not run on the twin, so its sends are not measured here.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
spec = importlib.util.spec_from_file_location("hostsim", HERE.parent / "hostsim.py")
hostsim = importlib.util.module_from_spec(spec)
sys.modules["hostsim"] = hostsim
spec.loader.exec_module(hostsim)

pytest.importorskip("labkit")
if shutil.which("cc") is None:
    pytest.skip("no C compiler", allow_module_level=True)


def test_the_plant_sends_input_every_8_ms(tmp_path: Path) -> None:
    out = tmp_path / "out"
    hostsim.simulate(ROOT / "reference/firmware", [3], 2, out)
    log = (out / "s3-p0/P/dump/n2.log").read_text()
    # A line is logged only when the input word changes, so seq counts the sends between two lines.
    lines = [(int(t), int(seq)) for t, seq in
             re.findall(r"^IO (\d+) tx_input conn=A inputs=\w+ seq=(\d+)", log, re.M)]
    assert len(lines) > 10
    (first_t, first_seq), (last_t, last_seq) = lines[0], lines[-1]
    assert abs((last_t - first_t) / (last_seq - first_seq) - 8000) <= 1
    periods = [(t1 - t0) / (s1 - s0) for (t0, s0), (t1, s1) in zip(lines, lines[1:])]
    assert 7000 <= min(periods) and max(periods) <= 9000
