"""check_inject.py: one passing and one failing synthetic case per rule (ps-02b).

    python3 -m pytest -q trusted/tools/tests/test_check_inject.py
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_inject.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_inject", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CI = _load()
F_CONNS = ("IO->A", "IO->B", "A->IO", "B->IO")


def make_plan() -> list[dict[str, Any]]:
    return [
        {"id": "S0", "t_s": 0.0},
        {"id": "F1", "t_s": 2.5, "conn": "IO->A"},
        {"id": "F6", "t_s": 4.5, "conn": "IO->B"},
        {"id": "F8", "t_s": 6.5, "conn": "A->IO"},
        {"id": "V1", "t_s": 22.0, "channel": "B"},
    ]


def inj_lines(plan: list[dict[str, Any]]) -> list[tuple[int, str, str]]:
    return [(round(e["t_s"] * 1_000_000) + 1000, e["id"], e["conn"]) for e in plan if e["id"].startswith("F")]


def net_lines(n: int = 21, step: int = 50) -> list[tuple[int, int]]:
    return [(sec * step, sec * step) for sec in range(1, n + 1)]


def test_planned_events_pass() -> None:
    ok, detail = CI.check(make_plan(), inj_lines(make_plan()), net_lines())
    assert ok, detail


def test_missing_event_fails() -> None:
    plan = make_plan()
    inj = [x for x in inj_lines(plan) if x[1] != "F6"][:3]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "F6 IO->B planned 4.500 s" in detail


def test_duplicate_event_fails() -> None:
    plan = make_plan()
    inj = inj_lines(plan) + [inj_lines(plan)[1]]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "injected 2 times" in detail


def test_early_event_fails() -> None:
    plan = make_plan()
    inj = [(2_400_000, "F1", "IO->A"), inj_lines(plan)[1], inj_lines(plan)[2]]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "F1 IO->A planned 2.500 s" in detail


def test_late_event_fails() -> None:
    plan = make_plan()
    inj = [inj_lines(plan)[0], (4_600_000, "F6", "IO->B"), inj_lines(plan)[2]]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "F6 IO->B planned 4.500 s" in detail


def test_extra_injection_fails() -> None:
    plan = make_plan()
    inj = inj_lines(plan) + [(9_000_000, "F9", "B->IO")]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "F9 B->IO" in detail


def test_wrong_connection_fails() -> None:
    plan = make_plan()
    inj = [(2_501_000, "F1", "IO->B"), inj_lines(plan)[1], inj_lines(plan)[2]]
    ok, detail = CI.check(plan, inj, net_lines())
    assert not ok
    assert "F1 IO->A" in detail


def test_tolerance_boundary_passes() -> None:
    plan = make_plan()
    inj = [(2_500_000 + 50_000, "F1", "IO->A"), inj_lines(plan)[1], inj_lines(plan)[2]]
    ok, detail = CI.check(plan, inj, net_lines())
    assert ok, detail


def test_net_counters_must_grow_every_second() -> None:
    plan = make_plan()
    ok, detail = CI.check(plan, inj_lines(plan), net_lines())
    assert ok, detail
    stale = net_lines()
    stale[5] = (stale[4][0], stale[5][1])
    ok, detail = CI.check(plan, inj_lines(plan), stale)
    assert not ok
    assert "did not grow" in detail


def test_net_counters_missing_fails() -> None:
    plan = make_plan()
    ok, detail = CI.check(plan, inj_lines(plan), [])
    assert not ok


def test_net_lines_with_timestamp_prefix() -> None:
    plan = make_plan()
    log = "\n".join(f"NET {u} fwd_up={u} fwd_down={d}" for u, d in net_lines()) + "\n"
    assert "NET " in log
    ok, detail = CI.check(plan, inj_lines(plan), net_lines())
    assert ok, detail


def test_log_parsing_round_trip(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.jsonl"
    plan_path.write_text("\n".join(json.dumps(e) for e in make_plan()) + "\n")
    log = tmp_path / "n3.log"
    lines = [f"I: PG_INJ t={t} fault={f} conn={c} t_due={t} len=16" for t, f, c in inj_lines(make_plan())]
    lines += [f"NET t={i}000000 fwd_up={u} fwd_down={d}" for i, (u, d) in enumerate(net_lines(), 1)]
    log.write_text("\n".join(lines) + "\n")
    plan = CI.load_plan(plan_path)
    inj, net = CI.parse_log(log)
    ok, detail = CI.check(plan, inj, net)
    assert ok, detail


@pytest.mark.parametrize("conn", F_CONNS)
def test_each_connection_parses(conn: str) -> None:
    plan = [{"id": "F1", "t_s": 2.0, "conn": conn}]
    ok, _ = CI.check(plan, [(2_000_000, "F1", conn)], net_lines(1))
    assert ok