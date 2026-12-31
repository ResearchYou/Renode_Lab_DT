"""judge.py on a committed flown excerpt, on void logs, and on panel.py's own flights."""
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import judge  # noqa: E402

panel = judge.panel
DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-flown.panel.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, json.loads((DATA / "l1s1.plan.json").read_text())


def test_flown_excerpt_passes():
    lines, plan = excerpt()
    result, meas, verdict = judge.judge(lines, plan)
    assert verdict == "pass", {c: w for c, w in result.items() if w}
    assert lines[0].startswith("0 S ") and lines[-1].endswith(" END")


def test_log_cut_before_end_is_void_not_fail():
    lines, plan = excerpt()
    for cut in (lines[:-1], lines[: len(lines) // 2], []):
        result, meas, verdict = judge.judge(cut, plan)
        assert verdict == "void" and not result


def test_a_half_last_line_is_not_a_record(tmp_path):
    lines, plan = excerpt()
    p = tmp_path / "panel.log"
    p.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:5], encoding="ascii")
    assert judge.read_log(p) == lines[:-1]
    assert judge.judge(judge.read_log(p), plan)[2] == "void"


def test_silent_log_fails_every_check_but_run_completes():
    lines, plan = excerpt()
    silent = [x for x in lines if " D " not in x and " BZ " not in x and " LAMP " not in x]
    result, meas, verdict = judge.judge(silent, plan)
    assert verdict == "fail"
    assert judge.failed(result) == tuple(c for c in result if c != "run-completes")


@pytest.mark.parametrize("level", (1, 2))
def test_model_flight_reference_passes(level):
    plan = panel.draw(level, 1)
    log, result, meas, verdict = judge.model_row(plan, "reference")
    assert verdict == "pass", {c: w for c, w in result.items() if w}


def test_model_flight_switches():
    plan = panel.draw(2, 1)
    for name, want in (("raw_irq", set()), ("raw_poll", set()), ("edge_a_rising", {"encoder"}),
                       ("key_edge_nodeb", {"encoder", "step"}),
                       ("no_hysteresis", {"hysteresis", "ack", "buzzer", "priority"})):
        log, result, meas, verdict = judge.model_row(plan, name)
        assert verdict == ("fail" if want else "pass") and set(judge.failed(result)) == want, name


def test_judge_run_needs_marker_and_first_line(tmp_path):
    lines, plan = excerpt()
    d = tmp_path / "r"
    d.mkdir()
    (d / "plan.json").write_text(json.dumps(plan), encoding="ascii")
    (d / "panel.log").write_text("\n".join(lines) + "\n", encoding="ascii")
    (d / "renode.log").write_text("PANEL_PLANT_FINISHED\n", encoding="ascii")
    assert judge.judge_run(d)[3] == "pass"
    (d / "renode.log").write_text("error CS0103\n", encoding="ascii")
    assert judge.judge_run(d)[3] == "void"
    (d / "renode.log").write_text("PANEL_PLANT_FINISHED\n", encoding="ascii")
    (d / "panel.log").write_text("\n".join(lines[1:]) + "\n", encoding="ascii")
    assert judge.judge_run(d)[3] == "void"

def test_display_text_cannot_start_a_log_line():
    """Review probe mp03-review-old/-new: the smoke firmware with `probe_log_inject` writes one
    frame whose text holds two line feeds. The first model logged three lines, two of them in
    the form of trusted lines; the repaired one logs a single D line."""
    old = (DATA / "probe-inject-old.head.txt").read_text(encoding="ascii").splitlines()
    new = (DATA / "probe-inject-new.head.txt").read_text(encoding="ascii").splitlines()
    assert old[1:4] == ["100 D 1 0 16 X", "99 END", "7 STAMP"]
    assert new[1] == "100 D 1 0 16 X?99 END?7 STAMP"
    assert not any(line in ("99 END", "7 STAMP") for line in new)
    assert all(line.split(" ", 2)[1] in ("S", "D", "STAMP", "EV", "IN", "BZ", "LAMP") for line in new)


def test_unprintable_display_byte_names_its_column():
    lines, plan = excerpt()
    changed, hit = [], False
    for line in lines:
        if " D 1 0 24 ALARM H OCCLUSION" in line:
            line = line[:-1] + "?"
            hit = True
        changed.append(line)
    assert hit
    result, meas, verdict = judge.judge(changed, plan)
    direct, _, direct_verdict = panel.evaluate(changed, plan)
    assert verdict == direct_verdict == "fail"
    assert judge.failed(result) == judge.failed(direct)
    assert result["alarm"]
    assert ("a character that is not printable was written at column 23 "
            "(shown as ?); a C string's end byte is one") in result["alarm"]
