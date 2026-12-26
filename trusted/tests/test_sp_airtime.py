"""Tests for trusted/tools/sp_airtime.py against the 23 measured reference rows (20 mg01 + 3 sp16)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

import sp_airtime

ROWS = Path(__file__).resolve().parent / "sp17_rows.tsv"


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


def test_sp17_fixture_has_23_rows():
    assert len(ROWS_DATA) == 23
    assert len({r["seed"] for r in ROWS_DATA}) == 22  # seed 11 ran twice (s11, s11-again)


@pytest.mark.parametrize("row", ROWS_DATA, ids=[str(s) for s in SEEDS])
def test_sp17_data_row(row):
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


@pytest.mark.parametrize("row", ROWS_DATA, ids=[str(s) for s in SEEDS])
def test_sp17_airtime_row(row):
    """airtime radio bytes for every station: measured bytes lie in the predictor's interval."""
    pred = _pred(row["seed"])
    for sid in (1, 2, 3):
        lo, hi = pred[sid]["radio_interval"]
        measured = row[f"radio_{sid}"]
        assert lo <= measured <= hi
