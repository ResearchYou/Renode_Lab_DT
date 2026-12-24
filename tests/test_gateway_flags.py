"""The trusted gateway refuses a right MAC over a wrong flags byte."""

from __future__ import annotations

from pathlib import Path

from host_twin import ROOT, run_twin

import sys

sys.path.insert(0, str(ROOT / "tests/mutations"))

import matrix  # noqa: E402


def test_identity_in_the_flags_byte_is_named(tmp_path: Path) -> None:
    tree = matrix.write_tree(ROOT, "arch_flags_leak", tmp_path / "tree")
    run_twin(tree, tmp_path / "run", suite=False)
    logs = "".join(p.read_text() for p in (tmp_path / "run/output").glob("gateway-*.log"))
    assert "reason=flags" in logs
