"""judge.py on runs flown in Renode (tests/data, run cl02-p4, seed 1) and on cargo.fly's own.

tests/data/<row>.{log,image}.gz are a run's cargo.log and image.bin; plan.txt is gen_plan's.
hangs_after_a_cut is from run cl03-p2.
"""
import gzip
import sys
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "tools"))
import gen_plan  # noqa: E402
import judge  # noqa: E402

cargo = gen_plan.cargo


def run_dir(tmp_path, row, cut_at=None):
    """A run directory from the stored flight of `row`; cut_at: keep that share of the log."""
    log = gzip.decompress((DATA / f"{row}.log.gz").read_bytes())
    if cut_at is not None:
        log = log[: int(len(log) * cut_at)]
    (tmp_path / "cargo.log").write_bytes(log)
    (tmp_path / "image.bin").write_bytes(gzip.decompress((DATA / f"{row}.image.gz").read_bytes()))
    (tmp_path / "plan.txt").write_text(gen_plan.text(cargo.draw(1, 1)), encoding="ascii")
    return tmp_path


def test_flown_plain_run_passes(tmp_path):
    _, verdict, bad, _ = judge.judge_run(run_dir(tmp_path, "plain"))
    assert (verdict, bad) == ("pass", ())


def test_flown_wrong_row_fails_its_checks(tmp_path):
    _, verdict, bad, _ = judge.judge_run(run_dir(tmp_path, "no_correct"))
    assert (verdict, set(bad)) == ("fail", {"durable", "correct"})


def test_flown_hung_firmware_ends_with_giveup_in_a_sweep(tmp_path):
    d = run_dir(tmp_path, "hangs_after_a_cut")
    tail = [x.split(" ", 1)[1] for x in (d / "cargo.log").read_text().splitlines()
            if not x.endswith("STAMP")][-3:]
    assert tail[0].startswith("REQ ") and " i=-1 " in tail[0] and tail[1:] == ["GIVEUP", "END"]
    _, verdict, bad, _ = judge.judge_run(d)
    assert (verdict, set(bad)) == ("fail", set(cargo.L1_CHECKS) - {"run-completes"})


@pytest.mark.parametrize("share", [0.5, 0.999])
def test_log_cut_before_end_is_void(tmp_path, share):
    d = run_dir(tmp_path, "plain", cut_at=share)
    assert " END\n" not in (d / "cargo.log").read_text()
    assert judge.judge_run(d)[1] == "void"


def test_renode_run_without_marker_is_void(tmp_path):
    d = run_dir(tmp_path, "plain")
    (d / "renode.log").write_text("error CS0103\n")
    assert judge.judge_run(d)[1] == "void"


def test_plan_of_another_seed_than_it_says_is_void(tmp_path):
    d = run_dir(tmp_path, "plain")
    text = (d / "plan.txt").read_text()
    (d / "plan.txt").write_text(text.replace("seed 1", "seed 2"))
    assert judge.judge_run(d)[1] == "void"


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("row", ["reference", "silent"])
def test_calibration_on_the_twin(tmp_path, row, level):
    expected = set() if row == "reference" else set(cargo.CHECKS[level]) - {"run-completes"}
    lines, image = cargo.fly(cargo.draw(level, 1), row)
    verdict, bad, _ = judge.evaluate(lines, image, cargo.draw(level, 1))
    assert set(bad) == expected
    assert verdict == ("fail" if expected else "pass")


def test_first_difference_names_the_line():
    lines, _ = cargo.fly(cargo.draw(1, 1), "reference")
    other = [x.replace("st=done", "st=full", 1) if " ANS " in x else x for x in lines]
    assert judge.first_difference(lines, lines) == "none"
    assert "st=full" in judge.first_difference(other, lines)


def test_the_twin_flies_the_benchs_data():
    """Run cl02-p4's first write: the bench's crc, which the model's own data do not have."""
    log = gzip.decompress((DATA / "plain.log.gz").read_bytes()).decode()
    req = next(x for x in log.splitlines() if " op=W " in x)
    n = int(req.split(" n=")[1].split()[0])
    assert cargo.crc(judge.bench_data(1, n)) == int(req.split("crc=")[1])
    lines, _ = judge.twin(cargo.draw(1, 1), "reference")
    assert req.split(" ", 1)[1] in [x.split(" ", 1)[1] for x in lines]
