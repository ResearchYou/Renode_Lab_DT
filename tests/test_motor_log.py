import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
sys.path.insert(0, str(ROOT / "trusted/model"))
import motor  # noqa: E402
import judge  # noqa: E402

DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-plain.motor.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = (DATA / "l1s1-plain.plan.txt").read_text(encoding="ascii").splitlines()
    return lines, plan


def test_flown_log_is_read_and_passes():
    lines, plan = excerpt()
    res = motor.evaluate(lines, plan, 1)
    assert judge.failed(res) == ()
    assert all(v[0] for v in res.values())


def test_truncated_log_is_void(tmp_path):
    lines, plan = excerpt()
    # a cut last line is not a record: read_log keeps only complete lines
    path = tmp_path / "cut.log"
    path.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:20], encoding="ascii")
    cut = judge.read_log(path)
    assert len(cut) == len(lines) - 1
    res, miss, verdict = judge.judge(cut, plan)
    assert verdict == "void"
    # no END line
    res, miss, verdict = judge.judge([x for x in lines if " END " not in x and not x.endswith(" END")], plan)
    assert verdict == "void"


def test_load_is_read():
    lines, plan = excerpt()
    ld = judge.load(lines)
    assert ld is not None
    instr, cap, span = ld
    assert span > 0.5 and 0 < instr / cap < 0.1