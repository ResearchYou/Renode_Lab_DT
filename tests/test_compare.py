from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "mutations"))
import compare  # noqa: E402

TABLE = {"in_place": ["flash_program"], "arm_in_place": ["flash_program"], "ring_7": ["ring_holds_eight"]}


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
    assert compare.compare({"ring_7": ["ring_holds_eight"]}, tmp_path)[0].startswith("OK ring_7")
