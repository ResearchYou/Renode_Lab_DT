"""judge.py, proof.py and rows.py on the committed excerpt of a flown run."""
import shutil

import judge
import proof
import rows


def run_dir(tmp_path, excerpt, label="reference", lines=None, marker=True):
    flown, plan = excerpt
    d = tmp_path / "run/output/output" / f"l1s1-{label}"
    d.mkdir(parents=True)
    (d / "bus.log").write_text("\n".join(lines or flown) + "\n")
    shutil.copy(judge.Path(__file__).parent / "data/l1s1-excerpt.plan.json", d / "plan.json")
    (d / "renode.log").write_text("BUS_PEER_FINISHED\n" if marker else "error CS0103\n")
    (d / "time.txt").write_text("wall=8.1 user=14.0 sys=1.0 maxrss_kb=700000\n")
    return d


def test_flown_row_passes(tmp_path, excerpt):
    assert judge.judge_run(run_dir(tmp_path, excerpt))[3] == "pass"


def test_without_the_models_marker_void(tmp_path, excerpt):
    assert judge.judge_run(run_dir(tmp_path, excerpt, marker=False))[3] == "void"


def test_missing_clock_event_is_void(excerpt):
    lines, plan = excerpt
    with_die = dict(plan, events=plan["events"] + [{"t": 1, "kind": "die", "who": 5}])
    assert judge.missing(lines, with_die) == ["EV die 5"]
    assert judge.judge(lines, with_die)[2] == "void"
    assert judge.missing(lines + ["5 EV die 5"], with_die) == []


def test_proof_table_and_pair(tmp_path, excerpt, capsys):
    run_dir(tmp_path, excerpt)
    run_dir(tmp_path, excerpt, label="again")
    assert proof.main([str(tmp_path / "run")]) == 0
    out = capsys.readouterr().out
    assert "1 of 1 runs pass every check" in out and "pair seed 1: bus.log equal" in out
    assert "first byte after a token or poll, us | 15000 |" in out


def test_proof_fails_a_silent_row(tmp_path, excerpt, capsys):
    silent = [x for x in excerpt[0] if " RX " not in x]
    run_dir(tmp_path, excerpt, lines=silent)
    assert proof.main([str(tmp_path / "run")]) == 1
    assert "token=0/1" in capsys.readouterr().out


def test_rows_marks_a_difference(tmp_path, excerpt, capsys):
    run_dir(tmp_path, excerpt, label="silent")
    rows.main([str(tmp_path / "run")])
    assert "DIFF" in capsys.readouterr().out      # the flown row is the plain firmware's
