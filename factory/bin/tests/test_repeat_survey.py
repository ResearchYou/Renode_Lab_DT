"""repeat_survey.py: pairs on one image, the files that count, and what is not a pair."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import repeat_survey as rs  # noqa: E402


def batch(runs: Path, where: str, digest: str, rows: dict[str, dict[str, str]], image: str = "reg/renode-lab/demo:d1-l1") -> None:
    folder = runs / where
    for name, files in rows.items():
        for file, text in files.items():
            path = folder / "output/batch" / name / "output" / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    (folder / "metrics.json").write_text(json.dumps({"image": image, "image_id": digest}))


def test_a_pair_in_one_batch_and_one_across_batches(tmp_path):
    batch(tmp_path, "d1/l1-first", "sha:1", {"reference@s1": {"bus.log": "a"}, "reference@s1-again": {"bus.log": "a"}, "starter@s1": {"bus.log": "x"}})
    batch(tmp_path, "d1/l1-rest/p2", "sha:1", {"reference@s1": {"bus.log": "b"}, "reference@s2": {"bus.log": "c"}})
    found = rs.survey(tmp_path)["demo:d1-l1"]
    assert (found["pairs"], found["files"], found["differ"], dict(found["names"])) == (2, 2, ["reference@s1"], {"bus.log": 1})


def test_another_build_of_the_same_tag_is_no_pair(tmp_path):
    batch(tmp_path, "d1/a", "sha:1", {"reference@s1": {"bus.log": "a"}})
    batch(tmp_path, "d1/b", "sha:2", {"reference@s1": {"bus.log": "b"}})
    assert rs.survey(tmp_path) == {}


def test_files_with_the_wall_clock_do_not_count(tmp_path):
    for where, stamp in (("d1/a", "1 s"), ("d1/b", "2 s")):
        batch(tmp_path, where, "sha:1", {"reference@s1": {"bus.log": "same", "log.txt": stamp, "renode.log": stamp, "results.json": stamp}})
    found = rs.survey(tmp_path)["demo:d1-l1"]
    assert (found["pairs"], found["files"], found["differ"]) == (1, 1, [])


def test_the_table_adds_up_by_scenario(tmp_path):
    batch(tmp_path, "d1/a", "sha:1", {"reference@s1": {"bus.log": "a"}, "reference@s1-again": {"bus.log": "b"}})
    batch(tmp_path, "d2/a", "sha:2", {"reference@s1": {"bus.log": "a"}, "reference@s1-again": {"bus.log": "a"}}, "reg/renode-lab/demo:d2-l1")
    text = rs.table(rs.survey(tmp_path))
    assert "| demo | 2 | 2 | 2 | 1 | `d1-l1`: reference@s1 (bus.log) |" in text and "| all | 2 | 2 | 2 | 1 | |" in text
