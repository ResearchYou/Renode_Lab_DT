"""replay_rejected.py: which submissions are collected, what the rows say, how a table is read."""
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import replay_rejected as rr  # noqa: E402

SOURCES = {"pinvault": {"image": "pinvault", "record": {"images": {1: "pv10-l1", 2: "pv10-l2"}},
                        "replay": {"past_red_suite": "PV_RUN_ANYWAY=1", "seed": "PV_SEED"}},
           "ghosttag": {"image": "ghosttag", "record": {"images": {1: "gt26-l1", 3: "gt26"}},
                        "replay": {"past_red_suite": "GT_ANYWAY=1"}},
           "aqualine": {"image": "aqualine", "record": {"images": {1: "aql24"}}}}
RED = [{"id": "build", "passed": True}, {"id": "native-tests", "passed": False, "detail": "3 of 4 cases right"},
       {"id": "answers", "passed": False, "detail": "not run: the host suite failed"}]


def session(root: Path, image: str, persona: str, runs: list[tuple[str, list[dict]]]) -> None:
    folder = root / f"{image.rpartition(':')[2]}--{persona}--20261230T0000{len(list(root.iterdir())):02d}Z/private"
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps({"image": f"renode-lab/{image}"}))
    for n, (source, checks) in enumerate(runs, 1):
        run = folder / f"runs/r{n:02d}"
        (run / "output/output").mkdir(parents=True)
        (run / "output/output/results.json").write_text(json.dumps({"checks": checks}))
        (run / "participant.txt").write_text("[FAIL] Your functions: 3 of 4 cases right; cut-9: expected 1, got | 0\n")
        code = run / "main.c"
        code.write_text(source)
        with tarfile.open(run / "firmware.tgz", "w:gz") as archive:
            archive.add(code, "src/main.c")


@pytest.fixture
def sessions(tmp_path):
    root = tmp_path / "sessions"
    root.mkdir()
    red_twin = RED[:2] + [{"id": "answers", "passed": False, "detail": "5 of 9 entries"}]
    session(root, "pinvault:pv10-l2", "ana-georgescu", [("a", RED), ("b", red_twin), ("a", RED), ("c", RED)])
    session(root, "pinvault:pv09-l2", "darius-stan", [("d", RED)])
    session(root, "ghosttag:gt26", "ana-georgescu", [("e", RED)])
    session(root, "aqualine:aql24", "ana-georgescu", [("f", RED)])
    return root


def test_a_finding_that_mentions_an_unjudged_part_is_still_a_failure():
    checks = RED + [{"id": "latch-up", "passed": False, "detail": "R14 FAIL (transients judged: 0 of 2; the others are not judged)"},
                    {"id": "deadline", "passed": False, "detail": "Not judged: no line in the log"}]
    assert rr.failed_checks({"checks": checks}) == ["native-tests", "latch-up"]


def test_only_firmwares_a_host_suite_alone_stopped_are_packed_once(sessions, tmp_path):
    packs = rr.pack(tmp_path / "out", SOURCES, sessions, ["1", "2"], [], False, {})
    assert {tag: [f["label"] for f in items] for tag, items in packs.items()} == {
        "pv10-l2": ["ana-georgescu-r01", "ana-georgescu-r04"], "gt26": ["ana-georgescu-r01"]}
    assert packs["pv10-l2"][0]["same_as"] == ["ana-georgescu-r03"]
    assert sorted(p.name for p in (tmp_path / "out/pv10-l2").iterdir()) == [
        "INDEX.json", "ROWS.tsv", "ana-georgescu-r01", "ana-georgescu-r04"]
    assert (tmp_path / "out/pv10-l2/ROWS.tsv").read_text().splitlines()[1] == \
        "ana-georgescu-r01@s2\tana-georgescu-r01\tPV_RUN_ANYWAY=1 PV_SEED=2"
    assert (tmp_path / "out/gt26/ROWS.tsv").read_text().splitlines()[0].endswith("\tGT_ANYWAY=1")


def test_older_tags_fly_on_the_image_asked_for(sessions, tmp_path):
    packs = rr.pack(tmp_path / "out", SOURCES, sessions, ["1"], ["pinvault"], True, {"pv10-l2": "pv11-l2"})
    assert sorted(f["label"] for f in packs["pv11-l2"]) == ["ana-georgescu-r01", "ana-georgescu-r04", "darius-stan-r01-pv09-l2"]
    assert json.loads((tmp_path / "out/pv11-l2/INDEX.json").read_text())["image"] == "renode-lab/pinvault:pv11-l2"


@pytest.mark.parametrize("rows, word", [
    ([], "NOT FLOWN"), ([("fail", ["native-tests"]), ("fail", ["native-tests"])], "SUSPECT"),
    ([("fail", ["native-tests"]), ("fail", ["native-tests", "answers"])], "WRONG"),
    ([("pass", []), ("pass", [])], "ACCEPTED"), ([("fail", ["native-tests"]), ("void", [])], "VOID")])
def test_a_suspect_is_failed_by_the_host_suite_alone_on_every_seed(rows, word):
    assert rr.verdict(rows) == word


def test_the_report_reads_the_tables_of_the_batches(sessions, tmp_path, capsys):
    out = tmp_path / "out"
    rr.pack(out, SOURCES, sessions, ["1"], ["pinvault"], False, {})
    part = out / "pv10-l2/runs/p1"
    part.mkdir(parents=True)
    (part / "table.tsv").write_text("label\texit\tverdict\tfailed\tseconds\tpeak_mib\n"
                                    "ana-georgescu-r01@s1\t1\tfail\tnative-tests\t9\t9\n"
                                    "ana-georgescu-r04@s1\t1\tfail\tnative-tests,answers\t9\t9\n")
    assert rr.main(["report", str(out)]) == 1
    text = capsys.readouterr().out
    assert "| ana-georgescu-r01 | SUSPECT | - | cut-9: expected 1, got \\| 0 |" in text
    assert "| ana-georgescu-r04 | WRONG | answers |" in text and "1 suspect" in text
