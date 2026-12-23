"""check_hmi.py: one passing and one failing synthetic case per rule (ps-02c).

    python3 -m pytest -q trusted/tools/tests/test_check_hmi.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_hmi.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_hmi", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CH = _load()


def make_plan() -> list[dict[str, Any]]:
    return [
        {"id": "S0", "t_s": 0.0},
        {"id": "H1", "t_s": 3.25, "cmd": "START", "n": 0},
        {"id": "H1", "t_s": 9.5, "cmd": "MUTE_CURTAIN", "n": 1},
        {"id": "H1", "t_s": 17.0, "cmd": "ACK", "n": 2},
        {"id": "O8", "t_s": 22.0, "what": "estop_reset_held_1s"},
    ]


def sent_for(plan: list[dict[str, Any]], offset_us: int = 1000) -> list[tuple[int, str]]:
    return [(round(e["t_s"] * 1_000_000) + offset_us, e["cmd"]) for e in plan if e["id"] == "H1"]


def test_planned_events_pass() -> None:
    ok, detail = CH.check(make_plan(), sent_for(make_plan()))
    assert ok, detail


def test_missing_event_fails() -> None:
    plan = make_plan()
    sent = [x for x in sent_for(plan) if x[1] != "MUTE_CURTAIN"]
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "H1 MUTE_CURTAIN planned 9.500 s: not sent" in detail


def test_wrong_command_fails() -> None:
    plan = make_plan()
    sent = [(t, "ACK" if c == "START" else c) for t, c in sent_for(plan)]
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "H1 START planned 3.250 s: not sent" in detail


def test_late_event_fails() -> None:
    plan = make_plan()
    sent = sent_for(plan)
    t, c = sent[0]
    sent[0] = (t + 25_000, c)
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "outside 0..20 ms after" in detail


def test_early_event_fails() -> None:
    plan = make_plan()
    sent = sent_for(plan)
    t, c = sent[1]
    sent[1] = (t - 5_000, c)
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "outside 0..20 ms after" in detail


def test_duplicate_event_fails() -> None:
    plan = [e for e in make_plan() if e["id"] in ("H1", "S0")]
    sent = sent_for(plan)
    sent = [sent[0], sent[1], (sent[1][0] + 2_000, "MUTE_CURTAIN"), sent[2]]
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "sent 2 times" in detail


def test_extra_command_fails() -> None:
    plan = make_plan()
    sent = sent_for(plan)
    sent.append((20_000_000, "START"))
    ok, detail = CH.check(plan, sent)
    assert not ok
    assert "START at 20.000000 s: not in the plan" in detail


def test_edge_of_tolerance_passes() -> None:
    plan = make_plan()
    sent = [(round(e["t_s"] * 1_000_000) + (20_000 if i == 0 else 0), e["cmd"])
            for i, e in enumerate(e for e in plan if e["id"] == "H1")]
    ok, detail = CH.check(plan, sent)
    assert ok, detail


def test_log_lines_parse_and_missing_log_handled() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        _check_log_parsing(Path(tmp))


def _check_log_parsing(tmp_path: Path) -> None:
    log = tmp_path / "n4.log"
    log.write_text(
        "PG_HMI t=3251000 cmd=START\n"
        "PG_HMI_STATUS t=3300000 src=A state=1 faults=0 err=0 count=0 strokes=0\n"
        "PG_HMI t=9501000 cmd=MUTE_CURTAIN\n"
        "PG_HMI t=17001000 cmd=ACK\n"
    )
    got = CH.parse_log(log)
    assert [c for _, c in got] == ["START", "MUTE_CURTAIN", "ACK"]
    ok, detail = CH.check(make_plan(), got)
    assert ok, detail
    assert CH.parse_log(tmp_path / "absent.log") == []
    main_code = 0
    import contextlib
    import io

    with contextlib.redirect_stdout(io.StringIO()) as out:
        arg_save = __import__("sys").argv
        __import__("sys").argv = ["check_hmi.py", str(tmp_path / "plan.jsonl"), str(log)]
        (tmp_path / "plan.jsonl").write_text(
            '{"id": "H1", "t_s": 3.25, "cmd": "START"}\n'
            '{"id": "H1", "t_s": 9.5, "cmd": "MUTE_CURTAIN"}\n'
            '{"id": "H1", "t_s": 17.0, "cmd": "ACK"}\n'
        )
        try:
            main_code = CH.main()
        finally:
            __import__("sys").argv = arg_save
    assert main_code == 0 and "hmi: PASS" in out.getvalue()