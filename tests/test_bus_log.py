"""The C# model's log as bus.py reads and judges it."""
import judge
from hub import bus


def test_every_byte_line_is_parsed(excerpt):
    lines, plan = excerpt
    frames, other = bus.parse(lines)
    fw = [f for f in frames if f[2] == "fw"]
    model = [f for f in frames if f[2] != "fw"]
    assert len(fw) > 50 and len(model) > 100
    assert all(f[7] for f in fw)
    assert {k for _, k, _ in other} == {"EV", "STAMP", "READ", "END"}


def test_flown_excerpt_passes(excerpt):
    lines, plan = excerpt
    result, meas, verdict = bus.evaluate(lines, plan)
    assert verdict == "pass", {c: w for c, w in result.items() if w}
    assert max(meas["use"]) <= bus.USE_LIMIT


def test_truncated_log_is_void(excerpt, tmp_path):
    lines, plan = excerpt
    cut = lines[: len(lines) // 2]
    assert bus.evaluate(cut, plan)[2] == "void"
    path = tmp_path / "bus.log"
    path.write_text("\n".join(cut) + "\n3000000 TX 6 5", encoding="ascii")    # a half line
    assert judge.read_log(path) == cut
    assert bus.evaluate(judge.read_log(path), plan)[2] == "void"


def test_a_missing_answer_fails(excerpt):
    lines, plan = excerpt
    silent = [x for x in lines if " RX " not in x]
    result, _, verdict = bus.evaluate(silent, plan)
    assert verdict == "fail" and result["token"] and result["poll-answer"]
