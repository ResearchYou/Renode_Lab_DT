import json
import os
import stat
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_record  # noqa: E402


@pytest.fixture
def lab(tmp_path):
    (tmp_path / "firmware").mkdir()
    (tmp_path / "output").mkdir()
    (tmp_path / "firmware" / "main.c").write_text("int main(void) { return 0; }\n")
    return {"LAB_RECORDS": str(tmp_path / "records"), "LAB_CLASS": "c1", "LAB_STUDENT": "ana",
            "LAB_FIRMWARE": str(tmp_path / "firmware"), "LAB_OUTPUT": str(tmp_path / "output")}


def run(env, returncode=0):
    token = run_record.start(env)
    run_record.finish(token, returncode)
    return Path(token["dir"])


def record(run_dir):
    return json.loads((run_dir / "record.json").read_text())


@pytest.mark.parametrize("raw, cut", [("a--b", "a-b"), ("ș/x", "x"), ("", "x"), ("a ./ b", "a-.-b"),
                                      ("n" * 50, "n" * 40), ("-ana-", "ana"), ("n" * 39 + "-m", "n" * 39),
                                      ("--", "x")])
def test_names_are_cut(raw, cut):
    assert run_record.clean_name(raw) == cut


def test_newest_session_is_reused_and_numbering_goes_on(lab):
    records = Path(lab["LAB_RECORDS"])
    (records / "c1--ana--20000101T000000Z").mkdir(parents=True)
    newest = records / "c1--ana--20010101T000000Z"
    newest.mkdir()
    first, second = run(lab), run(lab)
    third = run(dict(lab))  # the module holds no state: the same as after a restart
    assert [p.name for p in (first, second, third)] == ["r001", "r002", "r003"]
    assert {p.parents[2] for p in (first, second, third)} == {newest}
    assert record(third)["run"] == 3


def test_record_fields(lab):
    doc = record(run(lab, returncode=-15))
    assert (doc["schema"], doc["class"], doc["student"], doc["returncode"]) == (1, "c1", "ana", -15)
    assert (doc["source_files"], doc["firmware"], doc["copied"]) == (1, "firmware.tgz", [])
    assert doc["seconds"] >= 0 and doc["started_utc"] <= doc["ended_utc"]


def test_source_hash_follows_sources_not_build(lab):
    firmware = Path(lab["LAB_FIRMWARE"])
    first = record(run(lab))["source_sha256"]
    (firmware / "build").mkdir()
    (firmware / "build" / "app.elf").write_text("binary")
    assert record(run(lab))["source_sha256"] == first
    (firmware / "main.c").write_text("int main(void) { return 1; }\n")
    assert record(run(lab))["source_sha256"] != first


def test_archive_holds_sources_only(lab, tmp_path):
    firmware = Path(lab["LAB_FIRMWARE"])
    for folder in ("src", "build", ".git", "node_modules"):
        (firmware / folder).mkdir()
        (firmware / folder / "f.c").write_text(folder)
    (firmware / "big.bin").write_bytes(b"0" * (run_record.MAX_FILE + 1))
    (tmp_path / "secret").write_text("root only")
    (firmware / "link.c").symlink_to(tmp_path / "secret")
    os.mkfifo(firmware / "pipe.c")
    with tarfile.open(run(lab) / "firmware.tgz") as tar:
        assert tar.getnames() == ["main.c", "src/f.c"]


def test_only_fresh_output_is_copied(lab, tmp_path):
    output = Path(lab["LAB_OUTPUT"])
    (output / "results.json").write_text("stale")
    os.utime(output / "results.json", (1000, 1000))
    token = run_record.start(lab)
    (output / "sub").mkdir()
    (output / "sub" / "metrics.json").write_text("fresh")
    (output / "report.html").write_text("not kept")
    run_record.finish(token, 0)
    run_dir = Path(token["dir"])
    assert record(run_dir)["copied"] == ["sub/metrics.json"]
    assert (run_dir / "output" / "sub" / "metrics.json").read_text() == "fresh"
    assert not (run_dir / "output" / "results.json").exists()


def test_results_written_right_after_start_are_copied(lab):
    for _ in range(50):
        token = run_record.start(lab)
        (Path(lab["LAB_OUTPUT"]) / "results.json").write_text("{}")
        run_record.finish(token, 0)
        assert record(Path(token["dir"]))["copied"] == ["results.json"]


def test_too_large_firmware_keeps_no_archive(lab, monkeypatch):
    monkeypatch.setattr(run_record, "MAX_TOTAL", 10)
    run_dir = run(lab)
    assert record(run_dir)["firmware"] == "too large"
    assert not (run_dir / "firmware.tgz").exists()


def test_failing_recorder_does_not_raise(lab, monkeypatch, capsys):
    token = run_record.start(lab)

    def broken(*_):
        raise RuntimeError("disk\ngone")

    monkeypatch.setattr(run_record, "_write", broken)
    run_record.finish(token, 0)
    monkeypatch.setattr(run_record, "_session", broken)
    assert run_record.start(lab) is None
    assert capsys.readouterr().err == "[run-record] RuntimeError: disk gone\n" * 2


def test_recording_off_writes_nothing(lab, tmp_path):
    before = sorted(tmp_path.rglob("*"))
    token = run_record.start(dict(lab, LAB_RECORDS=""))
    run_record.finish(token, 0)
    assert token is None and sorted(tmp_path.rglob("*")) == before


def test_folder_and_file_modes(lab):
    previous = os.umask(0)
    try:
        token = run_record.start(lab)
        (Path(lab["LAB_OUTPUT"]) / "results.json").write_text("{}")
        run_record.finish(token, 0)
    finally:
        os.umask(previous)
    records = Path(lab["LAB_RECORDS"])
    for path in [records, *records.rglob("*")]:
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600), path
