"""judge.py, proof.py and rows.py on the committed excerpt of a flown run."""
import gzip
import shutil

import judge
import proof
import rows


def lines_and_plan():
    data = judge.Path(__file__).parent / "data"
    with gzip.open(data / "l1s1-plain.motor.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = (data / "l1s1-plain.plan.txt").read_text(encoding="ascii")
    return lines, plan


def run_dir(tmp_path, label="reference", lines=None, marker=True, plan=None):
    flown, want_plan = lines_and_plan()
    d = tmp_path / "run/output/output" / f"l1s1-{label}"
    d.mkdir(parents=True)
    (d / "motor.log").write_text("\n".join(lines if lines is not None else flown) + "\n")
    (d / "plan.txt").write_text(plan if plan is not None else want_plan)
    (d / "renode.log").write_text("MOTOR_PLANT_FINISHED\n" if marker else "error CS0103\n")
    (d / "time.txt").write_text("wall=8.1 user=14.0 sys=1.0 maxrss_kb=700000\n")
    return d


def test_flown_row_passes(tmp_path):
    assert judge.judge_dir(run_dir(tmp_path))[2] == "pass"


def test_without_the_model_marker_void(tmp_path):
    assert judge.judge_dir(run_dir(tmp_path, marker=False))[2] == "void"


def test_missing_load_lines_is_void():
    lines, plan = lines_and_plan()
    res, miss, verdict = judge.judge([x for x in lines if " LOAD " not in x], plan.splitlines())
    assert verdict == "void" and "LOAD" in miss


def test_missing_planned_event_is_void():
    lines, plan = lines_and_plan()
    res, miss, verdict = judge.judge([x for x in lines if " C cmd " not in x], plan.splitlines())
    assert verdict == "void" and "cmd" in " ".join(miss)


def test_idle_fails_over_the_limit(tmp_path):
    lines, plan = lines_and_plan()
    out = []
    for line in lines:
        w = line.split()
        if len(w) == 4 and w[1] == "LOAD":
            w[2] = str(int(w[2]) * 40)
            out.append(" ".join(w))
        else:
            out.append(line)
    res, miss, verdict = judge.judge(out, plan.splitlines())
    assert verdict == "fail" and "idle" in judge.failed(res)


def test_proof_table_and_pair(tmp_path, capsys):
    run_dir(tmp_path, label="reference")
    run_dir(tmp_path, label="again")
    assert proof.main([str(tmp_path / "run")]) == 0
    out = capsys.readouterr().out
    assert "1 of 1 runs pass every check" in out and "pair seed 1: motor.log equal" in out
    assert "idle, share of a never-idle processor | 0.5 |" in out


def test_rows_marks_a_difference(tmp_path, capsys):
    run_dir(tmp_path, label="commutation_polled_1ms")
    rows.main([str(tmp_path / "run")])
    assert "DIFF" in capsys.readouterr().out


def test_proof_reads_the_kit_labels(tmp_path, capsys):
    flown, plan = lines_and_plan()
    for label in ("reference@s1", "reference@s1-again"):
        d = tmp_path / "margins-l1/output/batch" / label / "output"
        d.mkdir(parents=True)
        (d / "motor.log").write_text("\n".join(flown) + "\n")
        (d / "plan.txt").write_text(plan)
        (d / "renode.log").write_text("MOTOR_PLANT_FINISHED\n")
        (d.parent / "results.json").write_text(
            '{"run": {"wall_seconds": {"total": 10.0}, "renode_cpu_seconds": 5.0}}')
    assert proof.main([str(tmp_path / "margins-l1")]) == 0
    out = capsys.readouterr().out
    assert "1 of 1 runs pass every check" in out and "pair seed 1: motor.log equal" in out
