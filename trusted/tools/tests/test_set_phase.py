"""The phase goes into one place of the bus controller, once."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import set_phase  # noqa: E402

PLACE = set_phase.MARKER + b"\xff" * 4


def test_only_the_word_after_the_marker_changes() -> None:
    assert set_phase.with_phase(b"code" + PLACE + b"more", 0x1234) == b"codeHALOPHAS\x34\x12\0\0more"


@pytest.mark.parametrize("elf, phase", [(b"no place", 0), (PLACE + PLACE, 0), (PLACE, 10000), (PLACE, -1),
                                        (set_phase.MARKER + b"\0" * 4, 5)])
def test_anything_else_is_refused(elf: bytes, phase: int) -> None:
    with pytest.raises(ValueError):
        set_phase.with_phase(elf, phase)


def test_the_marker_is_the_one_in_the_source() -> None:
    source = (Path(__file__).resolve().parents[2] / "bc/src/main.c").read_text()
    assert "{{0x4F4C4148u, 0x53414850u}, 0xFFFFFFFFu}" in source
    assert (0x4F4C4148).to_bytes(4, "little") + (0x53414850).to_bytes(4, "little") == set_phase.MARKER
