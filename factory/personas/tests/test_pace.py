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


def test_truncate_cuts_a_long_insertion_after_the_budget(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "top\nbottom\n"})
    end = tree(tmp_path / "b", {"main.c": "top\n" + "".join(f"line{i}\n\n" for i in range(10)) + "bottom\n"})
    assert pace.truncate(start, end, 4) == (4, 6)
    assert (end / "main.c").read_text().splitlines() == ["top", "line0", "", "line1", "", "line2", "", "line3",
                                                          "", "bottom"]


def test_truncate_types_a_replacement_partially(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "x = 1;\ny = 2;\n"})
    end = tree(tmp_path / "b", {"main.c": "x = 10;\ny = 20;\n"})
    assert pace.truncate(start, end, 3) == (3, 1)
    assert (end / "main.c").read_text() == "x = 10;\n"
    assert pace.truncate(start, tree(tmp_path / "c", {"main.c": "z\n"}), 1) == (0, 3)


def test_truncate_new_and_deleted_files(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"gone.c": "one\ntwo\n", "keep.c": "k\n"})
    end = tree(tmp_path / "b", {"keep.c": "k\n", "new.c": "n1\nn2\nn3\n"})
    kept, dropped = pace.truncate(start, end, 2)
    assert (kept, dropped) == (2, 3)
    assert not (end / "gone.c").exists()   # the deletion (cost 2) comes first in file order and fits
    assert not (end / "new.c").exists()    # nothing of the new file was typed


def test_truncate_under_budget_changes_nothing(tmp_path: Path) -> None:
    start = tree(tmp_path / "a", {"main.c": "a\n"})
    end = tree(tmp_path / "b", {"main.c": "a\nb\n"})
    assert pace.truncate(start, end, 5) == (1, 0)
    assert (end / "main.c").read_text() == "a\nb\n"
