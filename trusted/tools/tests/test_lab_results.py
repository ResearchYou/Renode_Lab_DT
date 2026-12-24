"""lab_results.py: the declared checks agree in every place that lists them.

    python3 -m pytest -q trusted/tools/tests

Needs labkit 1.2.0: /opt/labkit in the image, else LABKIT_DIR (the directory holding `labkit/`).
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
ROOT = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
for place in (os.environ.get("LABKIT_DIR"), "/opt/labkit",
              str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
    if place and (Path(place) / "labkit/results.py").is_file():
        sys.path.insert(0, place)
        break
else:
    pytest.skip("no labkit on this host", allow_module_level=True)

import lab_results  # noqa: E402
import plc_report  # noqa: E402


def yaml_list(key: str) -> list[str]:
    text = (ROOT / "scenario.yaml").read_text()
    block = re.search(rf"^{key}:\n((?:  - .*\n)+)", text, re.MULTILINE)
    assert block, key
    return re.findall(r"  - (.*)\n", block.group(1))


def test_scenario_yaml_lists_the_checks_the_validator_reports() -> None:
    assert sorted(yaml_list("checks")) == sorted(lab_results.CHECKS)
    assert sorted(yaml_list("baseline")) == sorted(lab_results.STARTER_BASELINE)
    assert set(yaml_list("checks_core")) <= set(lab_results.CHECKS)
    # native-tests and build come from the entrypoint, the rest from plc_report.py
    assert len(plc_report.CHECKS) == len(lab_results.CHECKS) - 2
