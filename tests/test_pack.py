"""The pack for the first `lab batch` of an image: every row names a tree that is there."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from labkit import matrix

ROOT = Path(__file__).resolve().parents[1]


def test_the_pack_has_every_expected_firmware_of_all_levels(tmp_path):
    kit = str(Path(matrix.__file__).resolve().parents[1])
    subprocess.run(["sh", str(ROOT / "tests/renode/matrix.sh"), str(tmp_path / "pack")], check=True,
                   capture_output=True, env=dict(os.environ, PYTHONPATH=kit))
    lines = (tmp_path / "pack/ROWS.tsv").read_text().splitlines()
    rows = {label: (tree, env) for label, tree, env in (line.split("\t") for line in lines[1:])}
    assert len(rows) == len(lines) - 1
    for label, (tree, env) in rows.items():
        folders = re.findall(r"(?:base|overlay)=(\S+)", tree) or [tree]
        assert all((tmp_path / "pack" / f).is_dir() for f in folders), label
        level = "4" if "l4" in label else "2" if "l2" in label else "3"
        assert f"LAB_LEVEL={level} " in env and all(f.startswith(f"l{level}/") for f in folders), label
    for level, settings in ((2, ("l2s1", "l2s2")), (3, ("s1", "s2")), (4, ("l4s1", "l4s2"))):
        expected = matrix.parse_expected((ROOT / f"tests/mutations/EXPECTED_L{level}").read_text()).mutants
        for setting in settings:
            assert ({r.split("@")[0] for r in rows if r.endswith("@" + setting)}
                    == {"reference", "starter", *expected} - {"determinism", "l4_determinism"})
        for name in {"determinism", "l4_determinism"} & set(expected):
            assert {r for r in rows if r.startswith(name + "@")} == {f"{name}@b", f"{name}@c"}
