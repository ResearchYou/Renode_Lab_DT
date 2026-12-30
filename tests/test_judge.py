"""judge.py on parti.py's own flights (the calibration), on a committed flown log, on cuts."""
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402

parti = gen_plan.parti
DATA = Path(__file__).parent / "data"


def flown():
    """run pb01-final2, plain_s1: the bench's log of the smoke supervisor, seed 1."""
    with gzip.open(DATA / "l1s1-flown.bench.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = gen_plan.from_json((DATA / "l1s1.plan.json").read_text())
    syms = json.loads((DATA / "l1s1.syms.json").read_text())
    return lines, plan, syms


def test_model_reference_passes_and_silent_fails_all_but_completion():
    plan = parti.draw(1, 1)
    assert judge.judge(parti.fly(plan, "reference"), plan)[:2] == ("pass", ())
    verdict, bad, _ = judge.judge(parti.fly(plan, "silent"), plan)
    assert verdict == "fail" and len(bad) == 8
    assert bad == tuple(c for c in parti.CHECKS[1] if c != "run-completes")


def test_flown_log_passes():
    lines, plan, syms = flown()
    verdict, bad, why = judge.judge(lines, plan, syms)
    assert verdict == "pass", why
    assert lines[0].startswith("0 MODEL partisafe 1 ") and lines[-1].endswith(" END")


def test_flown_log_with_a_touch_fails_only_wall_write():
    lines, plan, syms = flown()
    assert judge.judge(lines[:-1] + ["6300000 TOUCH far", lines[-1]], plan, syms)[1] == (
        "wall-write",)


@pytest.mark.parametrize("cut", (-1, 2, 0))
def test_log_cut_before_end_is_void_not_fail(cut):
    lines, plan, syms = flown()
    part = lines[:cut] if cut != 2 else lines[: len(lines) // 2]
    verdict, bad, _ = judge.judge(part, plan, syms)
    assert verdict == "void" and bad == ()


def test_the_elfs_addresses_judge_the_fault_targets():
    """The flown FAULT addresses are the image's, not the model's: without them report fails."""
    lines, plan, syms = flown()
    assert "report" in judge.judge(lines, plan)[1]
    assert parti.NEIGH == 0x20002100, "the constants are restored after a judgement"


def test_judge_run_needs_the_marker(tmp_path):
    lines, plan, syms = flown()
    (tmp_path / "plan.json").write_text(gen_plan.to_json(plan))
    (tmp_path / "syms.json").write_text(json.dumps(syms))
    (tmp_path / "bench.log").write_text("\n".join(lines) + "\n")
    for text, want in (("PARTI_BENCH_FINISHED\n", "pass"), ("error CS0103\n", "void"),
                       ("PARTI BENCH ERROR: x\nPARTI_BENCH_FINISHED\n", "void")):
        (tmp_path / "renode.log").write_text(text)
        assert judge.judge_run(tmp_path)[1][0] == want


def test_a_half_last_line_is_not_a_record(tmp_path):
    lines, plan, syms = flown()
    p = tmp_path / "bench.log"
    p.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:5])
    assert judge.read_log(p) == lines[:-1]


# ---- level 2 -------------------------------------------------------------------------------
def flown2(name):
    """A committed level 2 log of seed 1 with its plan and the build's addresses."""
    with gzip.open(DATA / f"l2s1-{name}.bench.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = gen_plan.from_json((DATA / "l2s1.plan.json").read_text())
    syms = json.loads((DATA / "l2s1.syms.json").read_text())
    return lines, plan, syms


def test_model_level_2_calibration():
    plan = parti.draw(2, 1)
    assert judge.judge(parti.fly(plan, "reference"), plan)[:2] == ("pass", ())
    assert judge.judge(parti.fly(plan, "quarantine_at_four"), plan)[:2] == ("fail", ("quarantine",))


def test_flown_level_2_log_passes():
    lines, plan, syms = flown2("flown")
    verdict, bad, why = judge.judge(lines, plan, syms)
    assert verdict == "pass", why
    assert lines[0].startswith("0 MODEL partisafe 1 level=2 ") and lines[-1].endswith(" END")


def test_flown_mutant_fails_its_set():
    """The smoke with SW_NO_QUARANTINE, flown on the twin."""
    lines, plan, syms = flown2("no_quarantine")
    assert judge.judge(lines, plan, syms)[:2] == ("fail", ("quarantine",))


def _run_dir(tmp_path, lines, plan, syms, rc):
    (tmp_path / "plan.json").write_text(gen_plan.to_json(plan))
    (tmp_path / "syms.json").write_text(json.dumps(syms))
    (tmp_path / "bench.log").write_text("\n".join(lines) + "\n")
    (tmp_path / "renode.log").write_text("")
    if rc is not None:
        (tmp_path / "rc.txt").write_text(f"rc={rc} limit_s=900\n")
    return tmp_path


def test_flown_no_deadline_cut_before_half_fails_run_completes(tmp_path):
    lines, plan, syms = flown2("no_deadline-cut")
    assert not lines[-1].endswith(" END")
    assert judge.judge(lines, plan, syms)[0] == "void", "the log alone cannot be judged"
    run = _run_dir(tmp_path, lines, plan, syms, 124)
    assert judge.judge_run(run)[1][:2] == ("fail", ("run-completes",))


@pytest.mark.parametrize("rc", (None, 1, 0))
def test_cut_log_not_stopped_by_the_budget_is_void(tmp_path, rc):
    lines, plan, syms = flown2("no_deadline-cut")
    run = _run_dir(tmp_path, lines, plan, syms, rc)
    assert judge.judge_run(run)[1][:2] == ("void", ())


def test_budget_after_half_of_the_plan_is_void(tmp_path):
    lines, plan, syms = flown2("flown")
    part = [x for x in lines if int(x.split()[0]) < plan.end * 3 // 4]
    run = _run_dir(tmp_path, part, plan, syms, 124)
    assert judge.judge_run(run)[1][:2] == ("void", ())
