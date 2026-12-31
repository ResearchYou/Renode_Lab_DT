"""From the participant's files to results.json and the exit status: check_core.py on generated
samples, and grade.py.

grade.py runs here with stand-ins for west and renode in a user namespace (it must be root to
build as another user); these tests are skipped where such a namespace is not available."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import synth as s

cc = s.cc
sys.path.insert(0, str(s.TOOLS.parent / "gen"))
import draw_run  # noqa: E402
import quake_gen  # noqa: E402
import replay  # noqa: E402

ROOT = s.TOOLS.parents[1]
pytest.importorskip("labkit.completion", reason="labkit 1.5 is not on this machine")
import grade  # noqa: E402


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("run")
    draw_run.write(draw_run.draw(7), out)
    truth = cc.load_truth(out / "truth.json")
    log = good(out, truth)
    (out / "n7.log").write_text("\n".join(log) + "\n")
    s.write_transmitters(log, out)
    return out


def good(out: Path, truth: cc.Truth) -> list[str]:
    z = {k: replay.station_z_ug(out, k) for k in cc.STATIONS}  # the dead one measures until it dies

    def rms(k: int, t_us: int) -> int:
        return round(replay.deviation_rms_ug(z[k], (t_us - 150_000) // 10_000, cc.RMS_WINDOW))

    def peak(k: int, pick_us: int) -> int:
        return round(10 * replay.peak(replay.band_passed_mg(z[k]), round(pick_us / 10_000), 100))

    return s.lines(truth, s.good_events(truth, rms, peak if truth.level == 2 else None))


def rewrite(run_dir: Path, tmp_path: Path, pattern: str, repl: str) -> Path:
    """n7's log, and the transmitters' records with it, of a run in which every match was sent
    as the replacement."""
    copy = shutil.copytree(run_dir, tmp_path / "run")
    log = copy / "n7.log"
    log.write_text(re.sub(pattern, repl, log.read_text()))
    s.write_transmitters(log.read_text().splitlines(), copy)
    return log


def verdicts(log: Path, _run_dir: Path) -> dict[str, bool]:
    doc = cc.judge(log, log.parent / "truth.json", log.parent)
    assert doc["void"] is None, doc["void"]
    return {c["id"]: c["passed"] for c in doc["checks"]}


def test_a_correct_run_on_a_drawn_event_passes(run_dir: Path) -> None:
    assert all(verdicts(run_dir / "n7.log", run_dir).values())


@pytest.mark.parametrize("rms", ["0", "60000", "65535", "700", "1400"])
def test_a_wrong_noise_rms_fails_sensor_health_only(run_dir: Path, tmp_path: Path,
                                                    rms: str) -> None:
    log = rewrite(run_dir, tmp_path, r"rms_ug=[1-9]\d*", f"rms_ug={rms}")
    assert [i for i, ok in verdicts(log, run_dir).items() if not ok] == ["sensor-health"]


def test_no_constant_noise_rms_passes(run_dir: Path, tmp_path: Path) -> None:
    """The floors of quake_gen.py: the best constant is out of the 20 % at some working station."""
    for i, rms in enumerate(range(560, 1300, 60)):
        (tmp_path / str(i)).mkdir()
        log = rewrite(run_dir, tmp_path / str(i), r"rms_ug=[1-9]\d*", f"rms_ug={rms}")
        assert not verdicts(log, run_dir)["sensor-health"], rms


def test_a_noise_rms_measured_once_fails_at_every_station(run_dir: Path, tmp_path: Path) -> None:
    truth = cc.load_truth(run_dir / "truth.json")
    log = (run_dir / "n7.log").read_text()
    for k in truth.working:
        first = next(f for f in cc.heartbeats(cc.parse_log_lines(log.splitlines()), k)
                     if f.t_us > cc.RMS_FROM_US)
        (tmp_path / str(k)).mkdir()
        frozen = rewrite(run_dir, tmp_path / str(k), rf"(HEARTBEAT src={k} .*rms_ug=)\d+",
                         rf"\g<1>{first.rms_ug}")
        assert [i for i, ok in verdicts(frozen, run_dir).items() if not ok] == ["sensor-health"], k


def test_a_run_cut_short_is_void(run_dir: Path, tmp_path: Path) -> None:
    """Evidence audit X1: a log that ends early was judged, and passed all but one check."""
    copy = shutil.copytree(run_dir, tmp_path / "run")
    lines = (run_dir / "n7.log").read_text().splitlines(keepends=True)
    for share in (0.25, 0.5, 0.9, 0.97, 0.995):
        (copy / "n7.log").write_text("".join(lines[:int(share * len(lines))]))
        doc = cc.judge(copy / "n7.log", copy / "truth.json", copy)
        assert doc["void"] and "incomplete" in doc["void"]["text"] or share < 0.6 and doc["void"]


def test_missing_samples_and_a_crash_are_void(run_dir: Path, tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    doc = cc.judge(run_dir / "n7.log", run_dir / "truth.json", tmp_path)
    assert "no record of what S1 transmitted" in doc["void"]["text"]
    for k in cc.STATIONS:
        shutil.copy(run_dir / f"n{k}.radio", tmp_path)
    doc = cc.judge(run_dir / "n7.log", run_dir / "truth.json", tmp_path)
    assert "no generated samples" in doc["void"]["text"]
    assert "unusable truth" in cc.judge(run_dir / "n7.log", tmp_path / "none", None)["void"]["text"]
    assert "no evidence log" in cc.judge(tmp_path / "none", run_dir / "truth.json",
                                         None)["void"]["text"]
    monkeypatch.setattr(cc, "check_retransmit", lambda *_a: 1 / 0)
    assert "crashed" in cc.judge(run_dir / "n7.log", run_dir / "truth.json", None)["void"]["text"]


# --- the verdicts in the report -------------------------------------------------------------------

def report(tmp_path: Path, drop: str | None = None, fail: str | None = None,
           void: dict | None = None) -> tuple[int, dict]:
    checks = [{"id": i, "passed": i != fail, "detail": "d",
               **({"expected": "a", "actual": "b", "at": 3.0} if i == fail else {})}
              for i in cc.CHECKS if i != drop]
    results = grade.Results(grade.SCENARIO_ID, grade.SCENARIO_TITLE)
    for i in ("native-tests", "detector-bench", "build", "trusted-inputs", "run-completes"):
        grade.add_check(results, i, True, "d")
    grade.add_run_checks(results, {"void": void, "checks": checks})
    code = results.write(tmp_path)
    return code, json.loads((tmp_path / "results.json").read_text())


def test_pass_and_fail(tmp_path: Path) -> None:
    code, doc = report(tmp_path)
    assert (code, doc["verdict"], doc["score"]["earned"]) == (0, "pass", 21)
    code, doc = report(tmp_path, fail="retransmit")
    assert (code, doc["verdict"], doc["score"]["earned"]) == (1, "fail", 20)
    row = next(c for c in doc["checks"] if c["id"] == "retransmit")
    assert (row["expected"], row["actual"], row["at"]) == ("a", "b", [3.0]) and row["see"]


def test_a_missing_verdict_is_void_not_a_failure(tmp_path: Path) -> None:
    code, doc = report(tmp_path, drop="sync-accuracy")
    assert (code, doc["verdict"]) == (3, "void")
    assert "sync-accuracy" in doc["infrastructure_error"]["text"]
    assert not [c for c in doc["checks"] if c["passed"] is False]


def test_the_validators_own_void_is_reported(tmp_path: Path) -> None:
    code, doc = report(tmp_path, void={"text": "n7 is gone", "t": 3.0, "events": ["x"]})
    assert (code, doc["infrastructure_error"]["text"]) == (3, "n7 is gone")


def test_scenario_yaml_lists_the_checks_of_the_report() -> None:
    ids = list(grade.CHECKS)
    assert set(cc.CHECKS) | {"native-tests", "detector-bench", "station-audit", "build",
                             "trusted-inputs", "run-completes"} == set(ids)
    text = (ROOT / "scenario.yaml").read_text()

    def listed(key: str) -> list[str]:
        block = re.search(rf"^{key}:\n((?:  - .*\n)+)", text, re.M).group(1)
        return sorted(re.findall(r"^  - ([a-z0-9-]+)$", block, re.M))

    assert listed("checks") == sorted(ids)
    assert listed("checks_level_2") == sorted(grade.CHECKS_L2) == sorted(cc.CHECKS_L2)
    assert listed("baseline") == sorted(grade.STARTER_BASELINE)


def test_the_statement_of_level_2_gives_its_checks_and_limits() -> None:
    text = " ".join((ROOT / "levels/2/problem/problem.md").read_text().split())
    checks = grade.checks_of(2)
    named = set(re.findall(r"`([a-z0-9-]+)` \(([a-z]+), weight (\d)\)", text))
    assert named == {(i, row[0], str(row[1])) for i, row in checks.items()}
    assert f"(of {sum(row[1] for row in checks.values())})" in text
    truth = cc.Truth(origin_ms=0, level=2)
    limits = {"sent at most 3 s after": truth.pick_latency_us == 3_000_000,
              "at most **5 s** after": cc.AMP_LATENCY_US == 5_000_000,
              "Limit: **20 %**": cc.PEAK_TOL == 0.2, "a **factor of 1.5** either way":
              cc.PD_FACTOR == 1.5, "Four beacons": cc.F7_CUTS == 4,
              "one to three of them": draw_run.F7_NACKS == (1, 2, 3)}
    assert not [phrase for phrase, right in limits.items() if not right or phrase not in text]


def test_the_statement_names_every_check_with_its_weight_and_every_evidence_field() -> None:
    weights = {(i, row[0], str(row[1])) for i, row in grade.CHECKS.items()}
    statement = (ROOT / "ide/problem/problem.md").read_text()
    assert set(re.findall(r"^- `([a-z0-9-]+)` \(([a-z]+), weight (\d)\)", statement,
                          re.M)) == weights
    assert f"(of {sum(int(w) for _i, _g, w in weights)})" in statement
    line = replay.evidence_from_ratios([0.0] * 50, 1, 30).line()
    fields = set(re.findall(r"([\w.]+)=", line))
    assert fields == set(re.findall(r"^\| `([\w.]+)` \|", statement.split("line of evidence")[1],
                                    re.M))


def test_the_statement_gives_the_validators_limits() -> None:
    text = " ".join((ROOT / "ide/problem/problem.md").read_text().split())
    limits = {"within **2 ms**": cc.SYNC_TOL_US == 2_000, "within **100 ms**":
              cc.PICK_TOL_US == 100_000, "at most 2 s after the arrival":
              cc.PICK_LATENCY_US == 2_000_000, "100 ms early or late":
              cc.HEARTBEAT_TOL_US == 100_000, "at most 4.1 s after its first beacon":
              cc.SYNC_DELAY_US + cc.HEARTBEAT_PERIOD_US + cc.HEARTBEAT_TOL_US == 4_100_000,
              "at most 14 bytes": cc.STATION_FRAME_MAX == 14,
              "at most **5.4 ms** after the slot": cc.START_MAX_US == 5_400, "below 50 ug": cc.RMS_FLAT_UG == 50,
              "within 20 % of the RMS": cc.RMS_TOL == 0.2, "compared from 10 s on":
              cc.RMS_FROM_US == 10_000_000, "sent 7 s or more after it":
              cc.DEAD_SEEN_US == 7_000_000, "at most **3** retransmissions":
              cc.MAX_RETRANSMITS == 3, "40 consecutive beacons": draw_run.F5_SKIPS == 40}
    assert not [phrase for phrase, right in limits.items() if not right or phrase not in text]


# --- grade.py -------------------------------------------------------------------------------------

# A pid namespace as well: the sandbox kills every process of its uid that it can see.
UNSHARE = ["unshare", "--user", "--map-root-user", "--map-auto", "--pid", "--fork",
           "--mount-proc"]


def namespace_works() -> bool:
    if not (shutil.which("unshare") and shutil.which("setpriv") and shutil.which("gcc")):
        return False
    probe = subprocess.run([*UNSHARE, "setpriv", "--reuid=61234", "--regid=61234",
                            "--clear-groups", "true"], capture_output=True, check=False)
    return probe.returncode == 0


needs_ns = pytest.mark.skipif(not namespace_works(), reason="no user namespace with uid 61234")
WEST = """\
#!/bin/sh
# The participant's build: writes an ELF header, and tries what a hostile CMakeLists.txt would.
{{ id -u; env | grep QN_; ls {base}/harness {base}/work; echo x >> {base}/out/results.json; }} 2>&1
[ ! -e {base}/fail-build ] || {{ echo "main.c:1: error: no"; exit 1; }}
while [ "$1" != -d ]; do shift; done
mkdir -p "$2/zephyr" && printf '\\177ELF' > "$2/zephyr/zephyr.elf"
[ ! -e {base}/link ] || ln -sf /etc/passwd "$2/zephyr/zephyr.elf"
[ ! -e {base}/open ] || echo "# mine" >> {base}/open/trusted.txt
sleep 300 >/dev/null 2>&1 &
"""
RENODE = """\
#!{python}
# Writes n7's log of a correct run for the event it finds, or fails in the way it is told to.
import sys, time
sys.path[:0] = [{here!r}]
from pathlib import Path
import test_verdict_flow as flow
base = Path({base!r})
run = base / "work/run"
(base / "renode-ran").touch()
if (base / "no-renode").exists():
    sys.exit(5)
resc = Path(sys.argv[-1])
if resc.parent.name in ("a", "b") and resc.parent.parent.name == "audit":
    sys.path[:0] = [str(base / "harness/tools"), str(base / "harness/gen"),
                    str(base / "harness/stationbench")]
    import json
    import bench_traces as bt
    import judge_run
    truth = json.loads((run / "truth.json").read_text())
    seed = truth["run"]["seed"]
    level = 2 if truth.get("level") == 2 else 1
    tr = bt.traces(seed, level)
    atruth = json.loads((resc.parent / "truth.json").read_text())
    lines = ["N7 boot role=0x514e007 origin_ms=20000 f5_origin_ms=20000 flags=0x80400000 nacks=0x0"]
    for us in range(0, 62_000_001, 200_000):
        lines.append(f"N7 t={{us}} tx type=BEACON src=0 seq=0 len=14 crc=ok")
    run_name = resc.parent.name
    for name, stations, trace_ids, judged in judge_run.AUDIT_LAYOUT:
        if name != run_name:
            continue
        for k, ti in zip(stations, trace_ids):
            if judged is not None and k not in judged:
                continue
            ppm = int(atruth["stations"][f"S{{k}}"]["drift_ppm"])
            boot_ms = judge_run.gen_resc.BOOT_OFFSET_MS[k]
            for w in tr[ti].picks:
                us = round(boot_ms * 1000 + judge_run.CTRL_DELAY_US
                           + (w - boot_ms // 10) * 10_000 * (1.0 - ppm * 1e-6))
                lines.append(
                    f"N7 t={{us + 1_000_000}} rx type=PICK src={{k}} seq={{k}} len=13 crc=ok "
                    f"slot={{k}} off_us=2500 air_us=13546 pick_t_us={{us}} peak_ug10=0")
    if (base / "audit-wrong").exists():
        for i, line in enumerate(lines):
            if "type=PICK" in line:
                del lines[i]
                break
    (resc.parent / "n7.log").write_text("\\n".join(lines) + "\\n")
    if (base / "audit-no-renode").exists():
        sys.exit(5)
    print(next(ln for ln in resc.read_text().splitlines() if ln.startswith("echo"))[6:-1])
    sys.exit(0)
if resc.name == "bench.resc":
    sys.path[:0] = [str(base / "harness/tools"), str(base / "harness/gen")]
    import json
    import bench as bench_tool
    import bench_traces as bt
    truth = json.loads((run / "truth.json").read_text())
    tr = bt.traces(truth["run"]["seed"], truth.get("level", 1))
    (run / "bench.log").write_text("\\n".join(bench_tool.expected_lines(tr)) + "\\n")
    print(next(ln for ln in resc.read_text().splitlines() if ln.startswith("echo"))[6:-1])
    sys.exit(0)
lines = flow.good(run, flow.cc.load_truth(run / "truth.json"))
stall, dead, early = ((base / name).exists() for name in ("stall", "dead", "early"))
if stall or early:
    lines = lines[:200]
if dead:
    lines = []
(run / "n7.log").write_text("\\n".join(lines) + "\\n")
flow.s.write_transmitters(lines, run)
while stall:
    pass
if dead:
    time.sleep(60)
if not early:
    print(next(ln for ln in Path(sys.argv[-1]).read_text().splitlines() if ln.startswith("echo"))[6:-1])
"""


@pytest.fixture()
def base(tmp_path: Path) -> Iterator[Path]:
    out = Path("/tmp") / f"qn-flow-{os.getpid()}-{tmp_path.name}"
    (out / "bin").mkdir(parents=True)
    for name, text in (("west", WEST.format(base=out)), ("renode", RENODE.format(
            base=str(out), here=str(Path(__file__).parent), python=sys.executable))):
        (out / "bin" / name).write_text(text)
        (out / "bin" / name).chmod(0o755)
    shutil.copytree(s.TOOLS.parent, out / "harness",
                    ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (out / "harness/n7.elf").write_bytes(b"\x7fELF")
    (out / "zcache").mkdir()
    (out / "harness").chmod(0o700)
    out.chmod(0o755)
    yield out
    subprocess.run([*UNSHARE, "rm", "-r", str(out)], check=False)


def run_grade(base: Path, firmware: Path, *args: str, **env: str) -> tuple[int, dict, str]:
    command = [sys.executable, "-P", str(base / "harness/tools/grade.py"), "--firmware",
               str(firmware), "--out", str(base / "out"), "--work", str(base / "work"),
               "--cache", str(base / "zcache"), *args]
    done = subprocess.run(
        [*UNSHARE, "sh", "-c", f"cd / && exec {shlex.join(command)}"],
        env={**os.environ, "PATH": f"{base}/bin:{os.environ['PATH']}", "QN_SEED": "7", **env},
        capture_output=True, text=True, check=False)
    assert "Traceback" not in done.stderr, done.stderr[-3000:]
    return done.returncode, json.loads((base / "out/results.json").read_text()), done.stderr


def states(doc: dict) -> dict[str, object]:
    return {c["id"]: "not run" if c.get("not_run") else c["passed"] for c in doc["checks"]}


REFERENCE = ROOT / "reference/station"
needs_reference = pytest.mark.skipif(not REFERENCE.is_dir(), reason="no reference here")


@needs_ns
@needs_reference
def test_the_reference_passes_and_its_build_sees_nothing(base: Path) -> None:
    code, doc, err = run_grade(base, REFERENCE)
    assert (code, doc["verdict"], doc["score"]["earned"]) == (0, "pass", 21), (doc, err)
    log = (base / "out/build.log").read_text()
    assert int(log.splitlines()[0]) >= 20000 and log.lower().count("permission denied") == 3
    assert err.index("host suite") < err.index("draw the run of seed 7")
    assert {w["label"].split(" (")[0] for w in doc["windows"]} >= {"no beacons", "truck at S3"}
    assert (base / "out/logs/n7.log").is_file()


def audit_state(doc: dict) -> dict:
    return next(c for c in doc["checks"] if c["id"] == "station-audit")


@needs_ns
@needs_reference
def test_audit_off_reports_station_audit_not_run_with_qn19s_score_and_exit(base: Path) -> None:
    code, doc, _err = run_grade(base, REFERENCE)
    assert (code, doc["verdict"], doc["score"]) == (
        0, "pass", {"earned": 21, "possible": 21, "percent": 100.0})
    row = audit_state(doc)
    assert row["passed"] is None and row["not_run"] is True
    assert not doc["run"].get("audit")
    assert not (base / "work/run/audit").exists()
    code, doc, _err = run_grade(base, ROOT / "firmware")
    assert (code, doc["verdict"], doc["score"]) == (
        1, "fail", {"earned": 1, "possible": 21, "percent": 4.8})
    row = audit_state(doc)
    assert row["passed"] is None and row["not_run"] is True


@needs_ns
@needs_reference
def test_the_audit_runs_after_the_network_run_when_QN_AUDIT_is_1(base: Path) -> None:
    code, doc, err = run_grade(base, REFERENCE, QN_AUDIT="1")
    assert (code, doc["verdict"], doc["score"]) == (
        0, "pass", {"earned": 24, "possible": 24, "percent": 100.0}), (doc, err)
    assert doc["run"]["audit"] is True
    row = audit_state(doc)
    assert row["passed"] is True and not row.get("not_run")
    assert "QN_AUDIT" not in (base / "out/build.log").read_text()
    audit_dir = base / "work/run/audit"
    assert (audit_dir / "a/n7.log").is_file() and (audit_dir / "b/n7.log").is_file()
    commands = json.loads((audit_dir / "commands.json").read_text())
    for name in ("a", "b"):
        spec = next(r for r in commands["runs"] if r["name"] == name)
        assert spec["stations"] == [1, 2, 3, 4, 5, 6]
        assert "--f5" in spec["command"] and "--f6" in spec["command"]
        assert str(commands["faults"]["f5_origin_ms"]) in spec["command"]
    assert commands["runs"][1]["traces"] == [6, 7, 0, 1, 2, 3]
    assert (base / "out/logs/audit-a-n7.log").is_file()
    code, doc, _err = run_grade(base, ROOT / "firmware", QN_AUDIT="1")
    assert (code, doc["verdict"], doc["score"]) == (
        1, "fail", {"earned": 1, "possible": 24, "percent": 4.2})


@needs_ns
@needs_reference
def test_a_wrong_audit_pick_fails_station_audit_only(base: Path) -> None:
    (base / "audit-wrong").touch()
    code, doc, _err = run_grade(base, REFERENCE, QN_AUDIT="1")
    assert (code, doc["verdict"]) == (1, "fail")
    assert (doc["score"]["earned"], doc["score"]["possible"]) == (21, 24)
    row = audit_state(doc)
    assert row["passed"] is False
    assert "trace " in row["detail"] and "expected " in row["detail"] and "got " in row["detail"]
    assert [c["id"] for c in doc["checks"] if c["passed"] is False] == ["station-audit"]


@needs_ns
@needs_reference
def test_an_audit_renode_failure_is_void(base: Path) -> None:
    (base / "audit-no-renode").touch()
    code, doc, _err = run_grade(base, REFERENCE, QN_AUDIT="1")
    assert (code, doc["verdict"]) == (3, "void")
    assert "audit run a" in doc["infrastructure_error"]["text"]
    assert not [c for c in doc["checks"] if c["passed"] is False]


@needs_ns
@needs_reference
def test_level_2_audit_judges_the_picks_only(base: Path) -> None:
    (base / "harness/level").write_text("2\n")
    code, doc, err = run_grade(base, ROOT / "reference/station_l2", QN_AUDIT="1")
    assert (code, doc["verdict"], doc["score"]) == (
        0, "pass", {"earned": 31, "possible": 31, "percent": 100.0}), (doc, err)
    row = audit_state(doc)
    assert row["passed"] is True
    assert "level 2 judges the picks only" in row["detail"]
    assert "ide/problem/problem.md:156" in row["detail"]


@needs_ns
@needs_reference
def test_level_2_comes_from_the_images_file(base: Path) -> None:
    (base / "harness/level").write_text("2\n")
    code, doc, _err = run_grade(base, REFERENCE)  # the untouched starter of level 2
    found = states(doc)
    assert code == 1 and found.pop("build") is True and found.pop("native-tests") is False
    assert set(found.values()) == {"not run"} and set(cc.CHECKS_L2) <= set(found)
    assert doc["score"] == {**doc["score"], "earned": 1, "possible": 28}
    assert not doc["task"]["regressions"]
    code, doc, err = run_grade(base, ROOT / "reference/station_l2")
    assert (code, doc["verdict"], doc["score"]["earned"]) == (0, "pass", 28), (doc, err)
    assert {w["label"].split(" (")[0] for w in doc["windows"]} >= {"knock at S5", "beacon cut off"}


@needs_ns
def test_a_red_build_or_host_suite_ends_the_run(base: Path) -> None:
    code, doc, _err = run_grade(base, ROOT / "firmware")
    found = states(doc)
    assert code == 1 and found.pop("native-tests") is False and found.pop("build") is True
    assert set(found.values()) == {"not run"} and doc["score"]["possible"] == 21
    assert not doc["task"]["regressions"]
    (base / "fail-build").touch()
    code, doc, _err = run_grade(base, ROOT / "firmware")
    found = states(doc)
    assert code == 1 and found.pop("build") is False and set(found.values()) == {"not run"}
    assert next(c for c in doc["checks"] if c["id"] == "build")["actual"] == "main.c:1: error: no"
    assert not (base / "renode-ran").exists()


@needs_ns
def test_only_a_matrix_goes_on_after_a_red_host_suite(base: Path) -> None:
    code, doc, _err = run_grade(base, ROOT / "firmware", QN_MATRIX="0")
    assert states(doc)["pick-accuracy"] == "not run" and "matrix" not in json.dumps(doc["run"])
    code, doc, err = run_grade(base, ROOT / "firmware", QN_MATRIX="1")
    found = states(doc)
    assert (code, doc["verdict"], found.pop("native-tests")) == (1, "fail", False)
    assert found.pop("station-audit") == "not run"
    assert set(found.values()) == {True} and doc["run"]["matrix_after_red_suite"] is True
    assert "QN_MATRIX is set" in err
    # what the participant starts never sees it
    assert "QN_MATRIX" not in (base / "out/build.log").read_text()


@needs_ns
@needs_reference
def test_a_link_for_an_elf_and_a_changed_file_fail(base: Path) -> None:
    (base / "link").touch()
    code, doc, _err = run_grade(base, REFERENCE)
    assert code == 1 and states(doc)["build"] is False
    (base / "link").unlink()
    (base / "open").mkdir()
    (base / "open").chmod(0o777)
    code, doc, _err = run_grade(base, REFERENCE, "--trusted", str(base / "open"))
    assert code == 1 and states(doc)["trusted-inputs"] is False
    assert not (base / "renode-ran").exists()


@needs_ns
@needs_reference
def test_who_ended_the_run_decides_between_failed_and_void(base: Path) -> None:
    (base / "stall").touch()  # uses processor time without end: the stations never sleep
    code, doc, _err = run_grade(base, REFERENCE, QN_CPU_BUDGET="4", RENODE_TIMEOUT="60")
    found = states(doc)
    assert (code, doc["verdict"], found["run-completes"]) == (1, "fail", False)
    assert found["heartbeat-rate"] == "not run" and doc["score"]["possible"] == 21
    (base / "stall").unlink()
    for flag, text in (("dead", "wall clock limit"), ("early", "stopped before its end marker"),
                       ("no-renode", "exit code 5")):
        (base / flag).touch()
        code, doc, _err = run_grade(base, REFERENCE, QN_CPU_BUDGET="4", RENODE_TIMEOUT="8")
        assert code == 3 and text in doc["infrastructure_error"]["text"], (flag, doc["summary"])
        assert not [c for c in doc["checks"] if c["passed"] is False]
        (base / flag).unlink()
    (base / "harness").chmod(0o755)
    code, doc, _err = run_grade(base, REFERENCE)
    assert code == 3 and "can read" in doc["infrastructure_error"]["text"]


def test_the_statements_say_why_a_limit_is_what_it_is_and_who_dies_in_level_2() -> None:
    one = " ".join((ROOT / "ide/problem/problem.md").read_text().split())
    two = " ".join((ROOT / "levels/2/problem/problem.md").read_text().split())
    assert "a right station can need 5.25 s" in one and "7 s or more after it" in one
    assert "1e-4 mg^2, because the window of a dead sensor holds rounding residue only" in two
    assert "from 0.8 to 1.0 Hz" in two and "two integrations make the noise there larger" in two
    names = sorted(quake_gen.DEAD_CHOICES_L2)
    assert f"that of {names[0]}, {names[1]} or {names[2]}" in two
    assert f"S{cc.F7_STATION}" not in names
    for text in (one, two):
        assert "jumps to an address where the chip has neither RAM nor flash; the report names the address" in text
        assert "processor budget fails only when it had done less than half of its planned time" in text
        assert "from half on the lab repeats it and nobody is blamed" in text
    assert "reject every burst of up to 0.5 s" in two and "accept every P wave that holds the ratio at or above 4.0 for 1.86 s" in two
    for term in ("| Pd |", "| AMP |", "| ACK |", "| STA |", "| LTA |"):
        assert term in two
    assert "The AMP's `seq` is not judged" in two
    assert "test_confirmation_count" not in two
    assert "problem/level2" not in two


@pytest.mark.parametrize("machine, cause", [("n2", "firmware"), ("n6", "firmware"), ("n7", "platform")])
def test_a_cpu_abort_is_the_firmwares_on_a_station_and_ours_on_n7(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, machine: str, cause: str) -> None:
    run = tmp_path / "run"
    run.mkdir()
    (run / "console.log").write_text("")
    (run / "n7.log").write_text("N7 boot role=0x514e007 origin_ms=20000 f5_origin_ms=20000 flags=0x0\n")
    record = {"exit_code": 154, "end_reached": False, "cpu_exceeded": False, "timed_out": False,
              "cpu_seconds": 3.0, "cpu_budget_seconds": 820.0, "wall_seconds": 3.0,
              "cpu_abort": {"machine": machine, "pc": "0x60000001",
                            "line": f"[ERROR] {machine}/cpu: CPU abort [PC=0x60000001]"}}
    monkeypatch.setattr(grade, "run_renode", lambda *_a, **_k: record)
    ending = grade.emulate(run)
    assert ending.cause == cause and "0x60000001" in ending.text
    if cause == "firmware":
        assert "where the chip has neither RAM nor flash" in ending.text
    else:
        assert f"trusted machine {machine}" in ending.text
    results = grade.Results(grade.SCENARIO_ID, grade.SCENARIO_TITLE)
    code = ending.stop(results, [{"id": i, "title": i, "group": "robustness", "weight": 1}
                                 for i in grade.CHECKS], tmp_path / "out")
    doc = json.loads((tmp_path / "out/results.json").read_text())
    assert code == (1 if cause == "firmware" else 3)
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is (False if cause == "firmware" else None)
