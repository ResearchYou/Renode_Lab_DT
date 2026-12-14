from __future__ import annotations

from pathlib import Path

import pace


def tree(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_changed_lines_ignores_blank_and_build_dirs(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "a\nb\n", "build/x.o": "junk\n"})
    end = tree(tmp_path / "b", {"main.c": "a\nB\n\n\nc\n", "build/x.o": "other\n"})
    assert pace.changed_lines(start, end) == 3  # -b +B +c


def test_block_cost_is_the_block_until_the_pace_then_proportional() -> None:
    assert pace.block_cost_minutes(0, 25, 20) == 20.0
    assert pace.block_cost_minutes(25, 25, 20) == 20.0
    assert pace.block_cost_minutes(50, 25, 20) == 40.0
    assert pace.block_cost_minutes(57, 25, 20) == 45.6
    assert pace.block_cost_minutes(500, None, 20) == 20.0
