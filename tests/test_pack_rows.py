"""One command writes the whole matrix: a row for everything EXPECTED names, and nothing else."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
import pack_rows  # noqa: E402


def expected(level: int) -> set[str]:
    text = (ROOT / "trusted/mutations/EXPECTED").read_text(encoding="utf-8")
    section = text.split(f"[level {level}]\n", 1)[1].split("\n[level ", 1)[0]
    return set(re.findall(r"^([\w-]+):", section, re.M))


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_pack_holds_every_expected_row_twice(level, tmp_path):
    assert pack_rows.main(["--level", str(level), "--out", str(tmp_path / "pack")]) == 0
    rows = [line.split("\t") for line in (tmp_path / "pack/ROWS.tsv").read_text(encoding="ascii").splitlines()]
    labels = [row[0] for row in rows]
    assert len(set(labels)) == len(labels)
    names = [label.split("@")[0] for label in labels]
    assert set(names) == expected(level)
    assert all(names.count(name) >= 2 for name in set(names) - {"reference-graded", "starter"})
    assert all((tmp_path / "pack" / row[1] / "src/sched.c").is_file() for row in rows)
