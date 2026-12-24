"""run_plc.sh runs as root beside participant processes: what it must not do.

    python3 -m pytest -q trusted/tools/tests
"""

from __future__ import annotations

import re
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent / "run_plc.sh").read_text()


def test_root_never_writes_a_log_inside_the_participants_directory() -> None:
    """The participant's modbus.c runs in the frame-layer test before the PLC build: a symlink it
    leaves at the path of the build log would make root overwrite the validator."""
    targets = re.findall(r'(?<![0-9&])>>?\s*"?([^\s"&]+)', SCRIPT)
    assert targets
    assert [target for target in targets if "USER_DIR" in target] == []


def test_the_elf_is_not_taken_through_a_symlink() -> None:
    assert '[ -L "$plc_elf" ]' in SCRIPT
