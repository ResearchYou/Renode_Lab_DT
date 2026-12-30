"""docs/margins.json and the Margins table of docs/INSTRUCTOR.md agree and cover every check."""
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOC = json.loads((ROOT / "docs" / "margins.json").read_text(encoding="ascii"))
CHECKS = list(yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))["checks"])


def test_schema_and_images():
    assert DOC["schema"] == "lab.margins/1"
    images = DOC["image"] if isinstance(DOC["image"], list) else [DOC["image"]]
    assert images == ["renode-lab/meterlink:lk08-l1", "renode-lab/meterlink:lk08-l2"]
    assert DOC["not_numeric"]


def test_every_check_is_accounted_for_once():
    named = {r["check"] for r in DOC["margins"]}
    assert named | set(DOC["not_numeric"]) == set(CHECKS)
    assert not named & set(DOC["not_numeric"])


def test_rows_follow_from_their_own_numbers():
    keys = set()
    for row in DOC["margins"]:
        for field in ("check", "level", "quantity", "unit", "sense", "limit", "worst",
                      "worst_draw", "draws", "drawn", "margin"):
            assert field in row, (field, row)
        assert row["sense"] in ("min", "max")
        distance = (row["limit"] - row["worst"]) if row["sense"] == "max" else (row["worst"] - row["limit"])
        assert row["margin"] == pytest.approx(distance / abs(row["limit"]), abs=1e-3), row
        assert row["margin"] >= 0.25, row
        assert row["draws"] >= 1
        key = (row["level"], row["check"], row["quantity"])
        assert key not in keys
        keys.add(key)


def instructor_rows():
    text = (ROOT / "docs" / "INSTRUCTOR.md").read_text(encoding="ascii")
    m = re.search(r"^## Margins\s*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    assert m, "INSTRUCTOR.md has no Margins section"
    body = m.group(1)
    between = re.search(r"<!-- margins -->\n(.*?)\n<!-- /margins -->", body, re.S)
    assert between, "Margins section lacks the marker comments"
    rows = []
    for line in between.group(1).splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if cells[0] == "Level":
            continue
        assert len(cells) == 8, cells
        level = int(cells[0])
        check = cells[1].strip("`")
        quantity = cells[2]
        m_lim = re.fullmatch(r"(at most|at least) ([0-9.]+) us", cells[3])
        m_worst = re.fullmatch(r"([0-9.]+) us", cells[4])
        m_margin = re.fullmatch(r"([0-9.]+) %", cells[7])
        assert m_lim and m_worst and m_margin, cells
        rows.append({"level": level, "check": check, "quantity": quantity,
                     "sense": "max" if m_lim.group(1) == "at most" else "min",
                     "limit": float(m_lim.group(2)), "worst": float(m_worst.group(1)),
                     "worst_draw": cells[5], "draws": int(cells[6]),
                     "margin": float(m_margin.group(1)) / 100})
    return rows


def test_table_and_json_agree():
    rows = instructor_rows()
    assert len(rows) == len(DOC["margins"])
    for table, doc in zip(rows, DOC["margins"]):
        assert table["level"] == doc["level"]
        assert table["check"] == doc["check"]
        assert table["quantity"] == doc["quantity"]
        assert table["sense"] == doc["sense"]
        assert table["limit"] == pytest.approx(doc["limit"])
        assert table["worst"] == pytest.approx(doc["worst"])
        assert table["worst_draw"] == doc["worst_draw"]
        assert table["draws"] == doc["draws"]
        assert table["margin"] == pytest.approx(doc["margin"], abs=0.001)