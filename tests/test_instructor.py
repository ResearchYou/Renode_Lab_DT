"""docs/INSTRUCTOR.md and docs/margins.json against the table and EXPECTED."""
from __future__ import annotations

import json
import re
from pathlib import Path

from labkit.matrix import parse_expected

import margins
import table

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "INSTRUCTOR.md").read_text()


def test_evidence_table_has_the_contracts_columns_and_every_check():
    assert "Trusted evidence source (file and line kind it reads) | Can the firmware write it?" in PAGE
    rows = dict(re.findall(r"^\| `([a-z-]+)` \| [12, ]+ \| (\d) \|", PAGE, re.M))
    assert set(rows) == set(table.BY_ID)
    assert {i: int(w) for i, w in rows.items()} == {i: max(r.weights) if 0 in r.weights else r.weights[0]
                                                    for i, r in table.BY_ID.items()}


def test_every_expected_row_is_listed():
    text = (ROOT / "trusted" / "mutations" / "EXPECTED").read_text()
    for level in ("1", "2"):
        for name in parse_expected(text, level).mutants:
            assert f"| `{name}` |" in PAGE, name


def test_margins_are_recomputed_and_cover_every_check():
    doc = json.loads((ROOT / "docs" / "margins.json").read_text())
    tag = doc["image"][0].removesuffix("-l1")
    assert re.fullmatch(r"tidemark:tm\d+", tag) and doc["image"] == [f"{tag}-l1", f"{tag}-l2"]
    for row in doc["margins"]:
        diff = row["worst"] - row["limit"] if row["sense"] == "min" else row["limit"] - row["worst"]
        assert row["margin"] == round(diff / row["limit"], 4)
    assert {r["check"] for r in doc["margins"]} | set(doc["not_numeric"]) == set(table.BY_ID)
    assert margins.table(doc["margins"]) in PAGE
    assert re.fullmatch(r"[0-9a-f]{8,40}", doc["commit"]) and min(r["margin"] for r in doc["margins"]) >= 0.25
