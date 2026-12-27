"""A log flown by MeterPeer.cs (run qt01-smoke2) read by meter.py's own parser."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402

meter = gen_plan.meter
LOG = (Path(__file__).parent / "data/smoke2-peer.log").read_text().splitlines()


def test_meter_parses_the_flown_log():
    log = meter.parse_log(LOG)
    assert log["model"] and log["end"] == 2_000_000 and log["start"] is not None
    assert len(log["edges"]) == 2 and [n for _, n in log["prd"]] == [1, 1]
    assert [v for _, v in log["temprd"]] == [2150, -525]
    assert len(log["sample"]) == 20
    assert meter.parse_request(bytes(b for _, b in log["reqs"][0]))[2] == 0x1234
    assert len(log["ans"]) == 1 and len(log["ans"][0][1]) == meter.ANS_LEN


def test_a_truncated_log_is_void():
    cut = LOG[: len(LOG) // 2]
    assert meter.parse_log(cut)["end"] is None
    verdicts, _ = meter.evaluate(cut, meter.draw(1, 1))
    assert {r for r, _ in verdicts.values()} == {"void"}
    assert "END" in verdicts["run-completes"][1]
