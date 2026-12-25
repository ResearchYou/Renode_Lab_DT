"""The host simulation runs the real nodes and judges them with the real validator."""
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


def test_reference_passes(tmp_path: Path) -> None:
    runs = hostsim.simulate(ROOT / "reference/firmware", [3], 2, tmp_path)
    assert [r["failed"] for r in runs] == [[]]


def test_target_only_defect_is_seen_by_the_unit_board_and_the_run(tmp_path: Path) -> None:
    """__arm__ is defined for the channel and the unit board and not for the native suite."""
    fw = tmp_path / "fw"
    shutil.copytree(ROOT / "reference/firmware", fw)
    src = fw / "src/twohand.c"
    text = src.read_text()
    new = re.sub(r"(bool pg_twohand_update\([^{]*\{)",
                 r"\1\n#if defined(__arm__)\n    now_ms = 0u;\n#endif", text)
    assert new != text
    src.write_text(new)
    (run,) = hostsim.simulate(fw, [3], 2, tmp_path / "out")
    assert "two-hand" in run["failed"]
    assert "native-suite" in run["failed"] and "on the board" in run["details"]["native-suite"]
