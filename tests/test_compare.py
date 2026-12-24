from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "mutations"))
import compare  # noqa: E402

TABLE = {"in_place": ({"flash_program"}, set()), "arm_in_place": ({"flash_program"}, set()),
         "ring_7": ({"ring_holds_eight"}, set())}


def record(base: Path, run: str, *failed: str, void: bool = False) -> None:
    out = base / run / "output" / "output"
    out.mkdir(parents=True)
    checks = [{"id": i, "passed": False} for i in failed] + [{"id": "get_info", "passed": True}]
    (out / "results.json").write_text(json.dumps({"void": void, "checks": checks}))


def test_a_run_is_matched_to_the_longest_name(tmp_path):
    names = list(TABLE)
    assert compare.mutant_of("yk13-mut-arm_in_place-s7", names) == "arm_in_place"
    assert compare.mutant_of("yk13-mut-in-place", names) == "in_place"
    assert compare.mutant_of("yk13-ref", names) is None


def test_every_run_of_a_mutant_has_to_agree(tmp_path):
    record(tmp_path, "mut-in_place-s1", "flash_program")
    record(tmp_path, "mut-in_place-s2")
    record(tmp_path, "mut-arm_in_place-s1", "flash_program", void=True)
    lines = compare.compare(TABLE, tmp_path)
    assert [line.split()[0] for line in lines] == ["DIFF", "OK", "DIFF", "DIFF"]
    assert "void run" in lines[0] and "got=-" in lines[2] and "no run found" in lines[3]


def test_the_recorded_yk12_format_still_reads(tmp_path):
    record(tmp_path, "yk12-mut-ring_7", "ring_holds_eight")
    assert compare.compare({"ring_7": TABLE["ring_7"]}, tmp_path)[0].startswith("OK ring_7")


def test_a_level_4_line_allows_the_checks_that_hang_on_the_draw(tmp_path):
    (tmp_path / "EXPECTED_L4").write_text("# x\nL4 l4_x: always=a,b sometimes=c\n")
    table = compare.expected_table(tmp_path / "EXPECTED_L4")
    assert table == {"l4_x": ({"a", "b"}, {"c"})}
    for run, failed in {"m-l4_x-s1": "ab", "m-l4_x-s2": "abc", "m-l4_x-s3": "ac", "m-l4_x-s4": "abd"}.items():
        record(tmp_path / "runs", run, *failed)
    assert [line.split()[0] for line in compare.compare(table, tmp_path / "runs")] == ["OK", "OK", "DIFF", "DIFF"]
