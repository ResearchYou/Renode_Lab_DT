"""Tests for trusted/tools/sp_airtime.py against the 25 measured reference rows
(20 mg01 + 3 sp16 + the 2 sp17 worst seeds 139 and 594 reflowed on sp16-l1)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

import sp_airtime

ROWS = Path(__file__).resolve().parent / "sp18_rows.tsv"


def load_rows():
    lines = ROWS.read_text().splitlines()
    header = lines[0].split("\t")
    out = []
    for line in lines[1:]:
        if not line.strip():
            continue
        vals = dict(zip(header, line.split("\t")))
        out.append({k: int(v) for k, v in vals.items()})
    return out


ROWS_DATA = load_rows()
SEEDS = [r["seed"] for r in ROWS_DATA]


@lru_cache(maxsize=None)
def _pred(seed: int):
    return sp_airtime.predict(seed)


def test_sp18_fixture_has_25_rows():
    assert len(ROWS_DATA) == 25
    assert len({r["seed"] for r in ROWS_DATA}) == 24  # seed 11 ran twice (s11, s11-again)


def test_sp18_stats():
    """6 rows exact on all six numbers, 19 rows by interval; widest interval 2800 B."""
    exact = 0
    for row in ROWS_DATA:
        pred = _pred(row["seed"])
        ok = True
        for sid in (1, 2, 3):
            if pred[sid]["data"] != row[f"data_{sid}"]:
                ok = False
            if pred[sid]["radio"] != row[f"radio_{sid}"]:
                ok = False
        assert ok or all(
            pred[sid]["data_interval"][0] <= row[f"data_{sid}"] <= pred[sid]["data_interval"][1]
            and pred[sid]["radio_interval"][0] <= row[f"radio_{sid}"] <= pred[sid]["radio_interval"][1]
            for sid in (1, 2, 3)
        )
        exact += int(ok)
    assert exact == 6
    widths = {
        hi - lo
        for row in ROWS_DATA
        for sid in (1, 2, 3)
        for lo, hi in (_pred(row["seed"])[sid]["data_interval"], _pred(row["seed"])[sid]["radio_interval"])
    }
    assert widths == {2 * sp_airtime.DATA_HALF, 2 * sp_airtime.RADIO_HALF}
    assert max(widths) == 2800


@pytest.mark.parametrize("row", ROWS_DATA, ids=[f"{s}-{i}" for i, s in enumerate(SEEDS)])
def test_sp18_data_row(row):
    """DATA bytes for every station lie in the predictor's interval; A matches the measured check."""
    pred = _pred(row["seed"])
    station = row["a"]
    got = pred[station]
    assert got["role"] == "A"
    assert got["data_interval"] == (got["data"] - sp_airtime.DATA_HALF, got["data"] + sp_airtime.DATA_HALF)
    assert row["data_a"] == row[f"data_{station}"]
    for sid in (1, 2, 3):
        lo, hi = pred[sid]["data_interval"]
        measured = row[f"data_{sid}"]
        assert lo <= measured <= hi


@pytest.mark.parametrize("row", ROWS_DATA, ids=[f"{s}-{i}" for i, s in enumerate(SEEDS)])
def test_sp18_airtime_row(row):
    """airtime radio bytes for every station: measured bytes lie in the predictor's interval."""
    pred = _pred(row["seed"])
    for sid in (1, 2, 3):
        lo, hi = pred[sid]["radio_interval"]
        measured = row[f"radio_{sid}"]
        assert lo <= measured <= hi
