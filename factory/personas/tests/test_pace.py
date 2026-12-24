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
    assert pace.changed_lines(start, end) == 2  # -b is free; +B +c


def test_deleting_lines_and_files_costs_nothing(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "old line one two three\nkeep this line\n", "gone.c": "removed line here\n"})
    end = tree(tmp_path / "b", {"main.c": "keep this line\n"})
    assert pace.changed_lines(start, end) == 0


def test_new_file_costs_its_non_blank_lines(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "old line one two three\n"})
    end = tree(tmp_path / "b", {"main.c": "old line one two three\n", "new.c": "first new line\n\nsecond new line\n   \n"})
    assert pace.changed_lines(start, end) == 2


def test_a_rewritten_line_costs_one_not_two(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "old line one two three\n"})
    end = tree(tmp_path / "b", {"main.c": "new line one two three\n"})
    assert pace.changed_lines(start, end) == 1


def long_function(count: int = 20) -> str:
    return "".join(f"    result_{i:02d} = combine(values[{i:02d}], weights[{i:02d}]);\n" for i in range(count))


def test_moving_a_function_to_another_file_costs_zero(tmp_path: Path) -> None:
    body = long_function()
    start = tree(tmp_path / "a", {"main.c": "int main(void) {\n" + body + "    return 0;\n}\n"})
    end = tree(tmp_path / "b", {"main.c": "int main(void) {\n    return 0;\n}\n", "helpers.c": body})
    assert pace.changed_lines(start, end) == 0


def test_moving_a_function_and_editing_three_lines_costs_three(tmp_path: Path) -> None:
    body = long_function()
    start = tree(tmp_path / "a", {"main.c": "int main(void) {\n" + body + "    return 0;\n}\n"})
    lines = body.splitlines(keepends=True)
    for i in (2, 7, 13):
        lines[i] = f"    result_{i:02d} = rescaled(values[{i:02d}], weights[{i:02d}]);\n"
    end = tree(tmp_path / "b", {"main.c": "int main(void) {\n    return 0;\n}\n", "helpers.c": "".join(lines)})
    assert pace.changed_lines(start, end) == 3


def test_new_line_identical_to_a_trivial_old_line_still_costs_one(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "void f(void) {\n    break;\n}\n"})
    for label, line in (("brace", "}"), ("break", "break;")):
        end = tree(tmp_path / label, {"main.c": "void f(void) {\n    break;\n}\n" + line + "\n"})
        assert pace.changed_lines(start, end) == 1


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


def test_typed_lines_by_file_add_up_to_changed_lines(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"a.c": "int moved_from_a_to_b;\n", "b.c": "x\n", "same.c": "y\n"})
    end = tree(tmp_path / "b", {"a.c": "int new_line_in_a;\n", "b.c": "x\nint moved_from_a_to_b;\nz\n", "same.c": "y\n"})
    assert pace.typed_lines_by_file(start, end) == {"a.c": 1, "b.c": 1}  # the moved line is free
    assert pace.changed_lines(start, end) == 2
