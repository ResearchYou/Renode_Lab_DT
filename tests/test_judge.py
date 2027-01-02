"""judge.py on the host model's own logs (calibration) and on logs flown in Renode."""
import gzip
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "model"))
import gen_plan  # noqa: E402
import judge  # noqa: E402
import solar  # noqa: E402

DATA = ROOT / "tests" / "data"


def flown(name):
    """A flown log.  silentA is older than the rest and stamps "100 STAMP 100", which judge.py
    no longer reads: its lines are brought to today's form here."""
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as f:
        return re.sub(r"(?m)^\d+ (?=STAMP )", "", f.read())


def plan_of(level, seed):
    return solar.draw(level, seed)


def test_calibration_reference_passes_both_levels():
    for level in (1, 2):
        plan = solar.draw(level, 1)
        logs = solar.fly(plan, gen_plan.design_cfg(level, "reference"))
        assert judge.judge(logs, plan)[0] == "pass"


def test_calibration_silent_fails_spec_section_6():
    for level, want in ((1, {"harvest", "charge-held"}),
                        (2, {"harvest", "short-off", "battery-off"})):
        plan = solar.draw(level, 1)
        logs = solar.fly(plan, gen_plan.design_cfg(level, "silent"))
        v, bad, _ = judge.judge(logs, plan)
        assert v == "fail" and set(bad) == want


def test_a_flown_reference_pair_passes():
    plan = plan_of(1, 1)
    texts = [gzip.open(DATA / f"l1s1_ref{p}.log.gz", "rt", encoding="ascii").read()
             for p in ("A", "B")]
    v, bad, why, _ = judge.judge_logs_text(texts, plan)
    assert (v, bad) == ("pass", ()), why


def test_a_flown_wrong_row_fails_as_the_host_model():
    plan = plan_of(1, 1)
    logs = [judge.read_log_text(flown(f"l1s1_{p}")) for p in ("silentA", "silentB")]
    v, bad, _ = judge.judge(logs, plan)
    host_bad = judge.judge(
        solar.fly(plan, gen_plan.design_cfg(1, "silent")), plan)[1]
    assert v == "fail" and set(bad) == set(host_bad) == {"harvest", "charge-held"}


def test_a_log_cut_before_end_is_void():
    text = gzip.open(DATA / "l1s1_refA.log.gz", "rt", encoding="ascii").read()
    lines = text.splitlines()
    plan = plan_of(1, 1)
    for cut in (len(lines) // 2, len(lines) - 1):
        cut_text = "\n".join(lines[:cut]) + "\n"
        v, _, _, _ = judge.judge_logs_text([cut_text], plan)
        assert v == "void"


def test_a_flown_level2_log_passes_its_run():
    text = gzip.open(DATA / "l2s1_refS.log.gz", "rt", encoding="ascii").read()
    v, bad, why, _ = judge.judge_logs_text([text], plan_of(2, 1))
    assert (v, bad) == ("pass", ()), why


def test_a_log_without_model_line_is_void():
    text = gzip.open(DATA / "l1s1_refA.log.gz", "rt", encoding="ascii").read()
    lines = [x for x in text.splitlines() if not x.startswith("MODEL")]
    v, _, _, _ = judge.judge_logs_text(["\n".join(lines) + "\n"], plan_of(1, 1))
    assert v == "void"


def test_a_stamp_has_one_form():
    assert judge.read_log_text("STAMP 100\n") == [("STAMP", 100)]
    assert judge.read_log_text("100 STAMP 100\n") == []
    assert judge.read_log_text("130 OUT 1 0\n") == []
