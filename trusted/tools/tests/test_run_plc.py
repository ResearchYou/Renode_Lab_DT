"""run_plc.sh, the trusted half of a run, does not touch what a participant can write."""

from __future__ import annotations

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "run_plc.sh"


def test_nothing_of_the_participant_but_the_elf_is_named() -> None:
    text = SCRIPT.read_text()
    assert "setpriv" not in text and "firmware_dir" not in text.lower()
    assert '"$WORK/plc.elf"' in text


def test_node_wipes_the_work_directory_and_keeps_it_from_others(tmp_path: Path) -> None:
    west = tmp_path / "west"
    west.write_text("#!/bin/sh\nexit 1\n")
    west.chmod(0o755)
    work = tmp_path / "plc"
    work.mkdir()
    (work / "stage.json").write_text("{}")
    done = subprocess.run(["bash", str(SCRIPT), "node", str(work)], env={"PATH": "/usr/bin:/bin", "WEST_PYTHON": str(west)},
                          capture_output=True, text=True)
    assert done.returncode == 3
    assert (tmp_path / "plc.platform_error").read_text() == "the trusted build of field_node failed\n"
    assert not (work / "stage.json").exists() and work.stat().st_mode & 0o777 == 0o700


def test_run_without_an_elf_is_a_platform_failure(tmp_path: Path) -> None:
    done = subprocess.run(["bash", str(SCRIPT), "run", "full", "30", str(tmp_path / "plc")], capture_output=True, text=True)
    assert done.returncode == 3 and "no PLC ELF" in (tmp_path / "plc.platform_error").read_text()
