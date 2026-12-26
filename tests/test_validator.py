"""The validator's mapping of a native flight's output directory through check_run.py and the
check table (SPEC section 8, part 4), without the cluster."""

import gzip
import json
import re
from pathlib import Path

import checks
import cs_twin
import grade
from cs_plan import draw

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/cs09"


def unpack(tmp_path: Path) -> Path:
    out = tmp_path / "out"
    out.mkdir()
    for path in FIXTURE.glob("*.gz"):
        (out / path.name[:-3]).write_bytes(gzip.decompress(path.read_bytes()))
    return out


def test_a_passing_native_flight_passes_every_run_check(tmp_path):
    out = unpack(tmp_path)
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 0
    run = {c["id"]: c for c in results._checks if c["id"] in checks.RUN_CHECKS}
    assert set(run) == set(checks.RUN_CHECKS)
    assert all(c["passed"] is True for c in run.values()), run


def test_a_trusted_log_cut_in_the_middle_is_void(tmp_path):
    out = unpack(tmp_path)
    lines = (out / "bus.log").read_text().splitlines()
    (out / "bus.log").write_text("\n".join(lines[: len(lines) // 2]) + "\n")
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 3
    doc = json.loads((tmp_path / "graded" / "results.json").read_text())
    assert doc["void"] is True and doc["verdict"] == "void"
    assert doc["infrastructure_error"]["text"]


def test_without_the_obc_frames_every_run_check_fails(tmp_path):
    out = unpack(tmp_path)
    # What the trusted nodes log with an OBC that sends nothing: no OBC frames, and the bus
    # battery is the replay with the switches never moved.
    for name in ("bus.log", "radio.log"):
        kept = [x for x in (out / name).read_text().splitlines()
                if not re.search(r" (RX|TELEM|ACK|HK) ", x)]
        (out / name).write_text("\n".join(kept) + "\n")
    plan = draw(1, 2)
    eps = [x for x in (out / "bus.log").read_text().splitlines() if " EPS " in x]
    rows = cs_twin.fly(plan, [], report_ms=[int(x.split()[0]) for x in eps])
    fixed, i = [], 0
    for line in (out / "bus.log").read_text().splitlines():
        if " EPS " in line:
            r = rows[i]
            i += 1
            line = re.sub(r"soc_mp=-?\d+", f"soc_mp={round(r.soc * 1000)}", line)
            line = re.sub(r"rep_u8=\d+", f"rep_u8={round(r.soc * 2)}", line)
            line = re.sub(r"adcs=1", "adcs=0", line)
            line = re.sub(r"heater=1", "heater=0", line)
            line = re.sub(r"payload=1 pay_w=\d+", "payload=0 pay_w=0", line)
        fixed.append(line)
    (out / "bus.log").write_text("\n".join(fixed) + "\n")
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 1
    failed = {c["id"] for c in results._checks if c["passed"] is False}
    assert failed == set(checks.RUN_CHECKS)


def test_every_failure_carries_expected_actual_and_at(tmp_path):
    out = unpack(tmp_path)
    # One targeted failure: a corrupted HK value age would be complex to fake, so drop one
    # ACK from the ground log; commands-accepted must fail with the three fields.
    lines = (out / "radio.log").read_text().splitlines()
    at = next(i for i, x in enumerate(lines) if " ACK " in x)
    del lines[at]
    (out / "radio.log").write_text("\n".join(lines) + "\n")
    code, results = grade.judge_output(out, 2, tmp_path / "graded")
    assert code == 1
    failed = [c for c in results._checks if c["passed"] is False]
    assert "commands-accepted" in {c["id"] for c in failed}
    for check in failed:
        assert check["expected"] and check["actual"] and check["at"], check
    check = next(c for c in failed if c["id"] == "commands-accepted")
    assert "250 ms" in check["expected"] and check["actual"].endswith("ms")


def test_the_check_table_has_every_requirement_once_and_names_the_levels():
    seen = {}
    for ident, (_group, _w1, _w2, _title, reqs) in checks.TABLE.items():
        for rid in reqs:
            assert rid not in seen, f"{rid} in {seen[rid]} and {ident}"
            seen[rid] = ident
    assert set(seen) == {f"R{i}" for i in range(1, 16)}
    assert set(checks.RUN_CHECKS) <= set(checks.TABLE)
    assert set(checks.baseline(1)) <= set(checks.ids_at(1))
    assert set(checks.baseline(2)) <= set(checks.ids_at(2))
    text = (ROOT / "scenario.yaml").read_text()
    for ident in checks.TABLE:
        assert f"  - {ident}\n" in text
    assert "evidence_files:\n  - bus.log\n  - radio.log\n" in text
