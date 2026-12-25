"""run_plc.sh, the trusted half of a run, does not touch what a participant can write."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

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


def test_a_prebuilt_node_that_does_not_match_its_sources_voids_the_run(tmp_path: Path) -> None:
    kit = next((path for path in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))
                if Path(path, "labkit/prebuilt.py").is_file()), None)
    if kit is None:
        pytest.skip("no labkit 1.6.0 on this host")
    shutil.copytree(SCRIPT.parent, tmp_path / "trusted/tools", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (tmp_path / "trusted/prebuilt").mkdir()
    work = tmp_path / "plc"
    done = subprocess.run(["bash", str(tmp_path / "trusted/tools/run_plc.sh"), "node", str(work)],
                          env={"PATH": os.environ["PATH"], "LABKIT_DIR": kit, "WEST_PYTHON": "/bin/false"}, capture_output=True, text=True)
    assert done.returncode == 3 and "is missing" in done.stderr
    assert "not the one its sources give" in (tmp_path / "plc.platform_error").read_text()


def test_run_without_an_elf_is_a_platform_failure(tmp_path: Path) -> None:
    done = subprocess.run(["bash", str(SCRIPT), "run", "full", "30", str(tmp_path / "plc")], capture_output=True, text=True)
    assert done.returncode == 3 and "no PLC ELF" in (tmp_path / "plc.platform_error").read_text()


@pytest.mark.parametrize("switch, lines", [({}, 0), ({"AQL_CPU_BUDGET_S": "60"}, 0), ({"AQL_ADVANCE_IMMEDIATELY": "1"}, 1)])
def test_real_time_is_let_go_only_by_the_switch(tmp_path: Path, switch: dict[str, str], lines: int) -> None:
    kits = [path for path in ("/opt/labkit", Path.home() / "Renode_Lab_DT-factory/factory/kit") if Path(path, "labkit/completion.py").is_file()]
    if not kits:
        pytest.skip("no labkit on this host")
    (tmp_path / "bin").mkdir()
    renode = tmp_path / "bin/renode"
    renode.write_text("#!/bin/sh\nexit 1\n")  # the script is written before Renode starts
    renode.chmod(0o755)
    work = tmp_path / "plc"
    (work / "field_node/build/zephyr").mkdir(parents=True)
    (work / "field_node/build/zephyr/zephyr.elf").write_bytes(b"\x7fELF")
    (work / "plc.elf").write_bytes(b"\x7fELF")
    env = {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "PYTHONPATH": str(kits[0]), "LABKIT_DIR": str(kits[0]), "PYTHONDONTWRITEBYTECODE": "1", **switch}
    subprocess.run(["bash", str(SCRIPT), "run", "full", "30", str(work)], env=env, capture_output=True)
    script = (work / "dump/aqualine.resc").read_text()
    assert script.count("SetGlobalAdvanceImmediately") == lines
    # the end marker is the last thing before quit, and how this Renode ended is on record
    assert script.rstrip().splitlines()[-2].startswith('echo "LABKIT-END ') and script.rstrip().endswith("quit")
    ended = json.loads((work / "renode.json").read_text())
    assert ended["exit_code"] == 1 and ended["end_reached"] is False
    assert ended["planned_seconds"] == 30.0 and ended["cpu_budget_seconds"] == float(switch.get("AQL_CPU_BUDGET_S", 900))
