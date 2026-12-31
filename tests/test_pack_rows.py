"""One command writes a level's whole matrix: every row EXPECTED names, at two seeds or more, and nothing else."""
import re
from pathlib import Path

import pytest

import pack_rows

ROOT = Path(__file__).resolve().parents[1]


def expected(level):
    text = (ROOT / "trusted/mutations/EXPECTED").read_text(encoding="utf-8")
    section = text.split(f"[level {level}]\n", 1)[1].split("\n[level ", 1)[0]
    return set(re.findall(r"^([\w-]+):", section, re.M))


@pytest.mark.parametrize("level", [1, 2])
def test_the_pack_holds_every_expected_row(level, tmp_path):
    assert pack_rows.main(["--level", str(level), "--out", str(tmp_path / "pack")]) == 0
    labels = [row.split("\t")[0] for row in (tmp_path / "pack/ROWS.tsv").read_text(encoding="ascii").splitlines()]
    names = [label.split("@")[0] for label in labels]
    assert len(set(labels)) == len(labels) and set(names) == expected(level)
    assert all(names.count(name) >= 2 for name in set(names) - {"reference-graded"})
