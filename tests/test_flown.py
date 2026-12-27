"""The judge on runs flown by sw03-q3wrong, seed 1, level 2: the reference made to reset itself after
its record, and the reference made to read a job register."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import judge  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"


def test_a_self_reset_after_the_record_passes_every_check():
    lines = (DATA / "selfreset/bench.log").read_text().splitlines()
    assert any(" SELFRESET " in x for x in lines)
    assert set(judge.judge(DATA / "selfreset").values()) == {"pass"}


def test_a_read_job_register_fails_every_check():
    got = judge.judge(DATA / "reread")
    assert all(r.startswith("fail") and "REREAD" in r for r in got.values()), got
