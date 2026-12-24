import pytest
from adapters import (ADAPTERS, CRASH, FAIL, PASS, UNJUDGED, find_logs, judge, kind_of, numeric_fields,
                      parse_verdicts, stored_verdicts, time_of)


def test_both_verdict_formats_are_read():
    text = "bus-rate: PASS seen=3\nsoc: NOT JUDGED infrastructure error\nFAIL  uds-read   no reply\nnoise PASS\n"
    assert parse_verdicts(text) == {"bus-rate": (PASS, "seen=3"), "soc": (UNJUDGED, "infrastructure error"),
                                    "uds-read": (FAIL, "no reply")}


def test_a_kind_is_the_line_without_its_values(adapter):
    assert kind_of(adapter, "BEAT t=1 value=2") == "BEAT"
    assert kind_of(adapter, "PLANT t=5 level=12.5 on") == kind_of(adapter, "PLANT t=9 level=3.0 on")
    assert kind_of(adapter, "PLANT t=5 on") != kind_of(adapter, "PLANT t=5 off")


@pytest.mark.parametrize("scenario,line,kind", [
    ("voltchain", "RX UP t_us=10 a5010203", "chain request cmd=02"),
    ("vangate", "N0 RX t=5 id=0x300 data=00", "can 0x300"),
    ("quakenet", "N7 t=12 rx type=hb src=3 seq=1", "rx hb S3"),
    ("halo", "HALO_EV t=4 sci-out bytes=3", "sci-out"),
])
def test_scenario_kinds(scenario, line, kind):
    assert kind_of(ADAPTERS[scenario], line) == kind


def test_times_and_fields():
    assert time_of("RX t_us=123 a5") == 123
    assert time_of("no time") is None
    assert numeric_fields("t=1 st=ok v=-2.5 id=0x1f") == {"t": "1", "v": "-2.5", "id": "0x1f"}


def test_judge_reads_stdout(adapter, tree, make_run):
    logs = find_logs(adapter, make_run("good"))
    assert {c: v for c, (v, _) in judge(adapter, tree, logs).items()} == {"rate": PASS, "value": PASS}


def test_judge_reads_results_json_when_nothing_is_printed(adapter, tree, make_run):
    logs = find_logs(adapter, make_run("empty", beats=0))
    assert {c: v for c, (v, _) in judge(adapter, tree, logs).items()} == {"rate": FAIL, "value": FAIL}


def test_a_validator_that_dies_is_a_crash_and_not_a_fail(adapter, tree, make_run):
    logs = find_logs(adapter, make_run("dead", extra="BOOM\n"))
    assert judge(adapter, tree, logs) == {CRASH: (FAIL, "boom at line 7")}


def test_a_run_without_every_file_is_not_replayable(adapter, make_run):
    from dataclasses import replace
    run = make_run("partial")
    assert find_logs(adapter, run) is not None
    assert find_logs(replace(adapter, needs=("truth.json",)), run) is None


def test_stored_verdicts_keep_void(tmp_path):
    (tmp_path / "results.json").write_text(
        '{"checks": [{"id": "a", "passed": true}, {"id": "b", "passed": null}, {"id": "c", "passed": false}]}')
    assert stored_verdicts(tmp_path) == {"a": PASS, "b": UNJUDGED, "c": FAIL}
