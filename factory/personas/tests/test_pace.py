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


def test_typing_minutes_is_pro_rata_without_a_minimum() -> None:
    assert pace.typing_minutes(0, 25, 20) == 0.0
    assert pace.typing_minutes(12, 25, 20) == 9.6
    assert pace.typing_minutes(57, 25, 20) == 45.6
    assert pace.typing_minutes(500, None, 20) == 0.0


def test_scaled_pace_converts_the_20_minute_pace() -> None:
    assert pace.scaled_pace(25, 40) == 50
    assert pace.scaled_pace(25, 20) == 25
    assert pace.scaled_pace(1, 5) == 1
    assert pace.scaled_pace(None, 40) is None


def test_allowance_is_twice_the_block_pace_for_20_and_30_minute_blocks() -> None:
    # A persona with 20 lines per 20 minutes: 20-minute block pace 20 -> allowance 40;
    # 30-minute block pace 30 -> allowance 60; no pace -> no allowance.
    assert pace.allowance(pace.scaled_pace(20, 20)) == 40
    assert pace.allowance(pace.scaled_pace(20, 30)) == 60
    # A persona with 10 lines per 20 minutes: 10 -> 20 and 15 -> 30.
    assert pace.allowance(pace.scaled_pace(10, 20)) == 20
    assert pace.allowance(pace.scaled_pace(10, 30)) == 30
    assert pace.allowance(None) is None
    assert pace.allowance(0) is None
