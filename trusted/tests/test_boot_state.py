"""Host tests for reference/station/bootloader/boot_state.c (sp-09 Part A).

Compiles the C harness against the real boot_state.c, sp_journal.c and sp_crc32.c with a
RAM-backed fake flash (program only clears bits; a write over non-erased bytes is caught).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRUSTED = TESTS_DIR.parent
ROOT = TRUSTED.parent
BOOT_STATE_C = ROOT / "reference" / "station" / "bootloader" / "boot_state.c"
COMMON = TRUSTED / "common"
HARNESS = TESTS_DIR / "boot_state_host.c"


def _build(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("boot_state_host") / "boot_state_host"
    cmd = [
        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O1",
        f"-I{BOOT_STATE_C.parent}", f"-I{COMMON}",
        str(HARNESS), str(BOOT_STATE_C),
        str(COMMON / "sp_journal.c"), str(COMMON / "sp_crc32.c"),
        "-o", str(out),
    ]
    subprocess.run(cmd, check=True)
    return out


@pytest.fixture(scope="module")
def host_bin(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build(tmp_path_factory)


def test_boot_state_suite(host_bin: Path) -> None:
    r = subprocess.run([str(host_bin), "suite"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("cut", range(28))
def test_torn_record_at_every_byte_boundary(host_bin: Path, cut: int) -> None:
    r = subprocess.run([str(host_bin), "torn", str(cut)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr