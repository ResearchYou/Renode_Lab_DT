"""tm06 item 5: the void audit (a failed check beats void; do-nothing runs fail, not void)."""
from __future__ import annotations

from pathlib import Path

import flight
import plan


def _empty_dir(base: Path, run: str, level: int, seed: int, log: str,
               plan_d=None) -> None:
    d = base / run
    d.mkdir(parents=True, exist_ok=True)
    d_plan = plan_d if plan_d is not None else (
        plan.draw_a(seed, level) if run == "a" else plan.draw_b(seed, level))
    plan.write(d_plan, d / "plan.txt", level)
    (d / "tm24.log").write_text(log, encoding="utf-8")
    (d / "uart.log").write_text("", encoding="utf-8")


def test_do_nothing_firmware_fails_not_void(tmp_path):
    base = tmp_path / "eval"
    _empty_dir(base, "a", 2, 1, "30000000 END\n")
    _empty_dir(base, "b", 2, 1, "2000000 END\n")
    findings, code = flight.judge_dir(base, 2, quiet=True)
    assert code == 1, [(f.id, f.status, f.detail) for f in findings]
    assert not any(f.status == "void" for f in findings)
    por = [f for f in findings if f.id == "por-recovery"][0]
    assert por.status == "fail"
    assert "no BROWNOUT line" in por.detail and "limit" in por.detail
    assert any(f.status == "fail" for f in findings)
    # The failed check makes the verdict fail, not void.
    out = tmp_path / "judged"
    _, code2 = flight.judge_dir(base, 2, out, quiet=True)
    assert code2 == 1
    import json
    doc = json.loads((out / "results.json").read_text())
    assert doc["verdict"] == "fail" and doc["void"] is False and doc["passed"] is False


def test_failed_check_beats_a_void_check_in_the_verdict(tmp_path):
    base = tmp_path / "eval"
    # Level 2 run A plan without the 0xFF window: boot-retry has nothing to judge (void),
    # the other checks fail on the do-nothing firmware -> verdict is fail, exit 1.
    d_plan = plan.draw_a(1, 2)
    d_plan["ff_ms"] = 0
    _empty_dir(base, "a", 2, 1, "30000000 END\n", plan_d=d_plan)
    _empty_dir(base, "b", 2, 1, "2000000 END\n")
    findings, code = flight.judge_dir(base, 2, quiet=True)
    statuses = {f.id: f.status for f in findings}
    assert statuses["boot-retry"] == "void"
    assert statuses["reset-timing"] == "fail"
    assert code == 1
    out = tmp_path / "judged"
    _, code2 = flight.judge_dir(base, 2, out, quiet=True)
    import json
    doc = json.loads((out / "results.json").read_text())
    assert doc["verdict"] == "fail" and doc["void"] is False


def test_void_only_when_nothing_failed(tmp_path):
    # A complete reference run whose plan draws no 0xFF window: boot-retry is void and
    # every other check passes, so the evaluation is void (exit 3).
    src = tmp_path / "ref"
    flight.run_variant("reference", 1, 2, src, quiet=True)
    plan_path = src / "a" / "plan.txt"
    d = plan.load(plan_path)
    d["ff_ms"] = 0
    plan.write(d, plan_path, 2)
    findings, code = flight.judge_dir(src, 2, quiet=True)
    assert code == 3, [(f.id, f.status, f.detail) for f in findings if f.status != "pass"]
    voided = [f.id for f in findings if f.status == "void"]
    assert voided == ["boot-retry"]
    assert all(f.status in ("pass", "void") for f in findings)