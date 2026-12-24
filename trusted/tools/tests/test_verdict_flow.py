"""From n7's log to results.json and the exit status: check_core.py --json, lab_results.py and
run_station.sh, with the noise RMS judged on generated samples.

run_station.sh runs here with stand-ins for west and renode in a user namespace (it must be
root to build as nobody); the test is skipped where such a namespace is not available."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import synth as s

cc = s.cc
sys.path.insert(0, str(s.TOOLS.parent / "gen"))
import draw_run  # noqa: E402
import replay  # noqa: E402

ROOT = s.TOOLS.parents[1]
LABKIT = next((p for p in (Path("/opt/labkit"),
                           Path.home() / "Renode_Lab_DT-factory/factory/kit")
               if (p / "labkit/results.py").is_file()), None)
needs_labkit = pytest.mark.skipif(LABKIT is None, reason="labkit is not on this machine")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("run")
    draw_run.write(draw_run.draw(3), out)
    truth = cc.load_truth(out / "truth.json")
    (out / "n7.log").write_text("\n".join(good(out, truth)) + "\n")
    return out


def good(out: Path, truth: cc.Truth) -> list[str]:
    z = {k: replay.station_z_ug(out, k) for k in truth.working}

    def rms(k: int, t_us: int) -> int:
        return round(replay.deviation_rms_ug(z[k], (t_us - 150_000) // 10_000, cc.RMS_WINDOW))

    return s.lines(truth, s.good_events(truth, rms))


def rewrite(run_dir: Path, tmp_path: Path, pattern: str, repl: str) -> Path:
    log = tmp_path / "n7.log"
    log.write_text(re.sub(pattern, repl, (run_dir / "n7.log").read_text()))
    return log


def verdicts(log: Path, run_dir: Path) -> dict[str, bool]:
    doc = cc.judge(log, run_dir / "truth.json", run_dir)
    assert doc["void"] is None, doc["void"]
    return {c["id"]: c["passed"] for c in doc["checks"]}


def test_a_correct_run_on_a_drawn_event_passes(run_dir: Path) -> None:
    assert all(verdicts(run_dir / "n7.log", run_dir).values())


@pytest.mark.parametrize("rms", ["0", "1000000", "65535", "700", "1400"])
def test_a_wrong_noise_rms_fails_sensor_health_only(run_dir: Path, tmp_path: Path,
                                                    rms: str) -> None:
    log = rewrite(run_dir, tmp_path, r"rms_ug=[1-9]\d*", f"rms_ug={rms}")
    assert [i for i, ok in verdicts(log, run_dir).items() if not ok] == ["sensor-health"]


def test_missing_samples_and_a_crash_are_void(run_dir: Path, tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    doc = cc.judge(run_dir / "n7.log", run_dir / "truth.json", tmp_path)
    assert "no generated samples" in doc["void"]["text"]
    assert "unusable truth" in cc.judge(run_dir / "n7.log", tmp_path / "none", None)["void"]["text"]
    assert "no evidence log" in cc.judge(tmp_path / "none", run_dir / "truth.json",
                                         None)["void"]["text"]
    monkeypatch.setattr(cc, "check_retransmit", lambda *_a: 1 / 0)
    assert "crashed" in cc.judge(run_dir / "n7.log", run_dir / "truth.json", None)["void"]["text"]


# --- lab_results.py ---------------------------------------------------------------------------

def lab_results(tmp_path: Path, *args: str) -> tuple[int, dict]:
    done = subprocess.run([sys.executable, str(s.TOOLS / "lab_results.py"), "--output",
                           str(tmp_path / "out"), *args], capture_output=True, text=True,
                          env={**os.environ, "LABKIT_DIR": str(LABKIT)}, check=False)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, json.loads((tmp_path / "out/results.json").read_text())


def documents(tmp_path: Path, drop: str | None = None, fail: str | None = None,
              void: dict | None = None) -> list[str]:
    checks = [{"id": i, "passed": i != fail, "detail": "d"} for i in cc.CHECKS if i != drop]
    (tmp_path / "checks.json").write_text(json.dumps({"void": void, "checks": checks}))
    (tmp_path / "native.json").write_text(json.dumps({"passed": True, "detail": "36 checks"}))
    return ["--checks", str(tmp_path / "checks.json"), "--native", str(tmp_path / "native.json")]


@needs_labkit
def test_pass_and_fail(tmp_path: Path) -> None:
    code, doc = lab_results(tmp_path, *documents(tmp_path))
    assert (code, doc["verdict"], doc["score"]["earned"]) == (0, "pass", 16)
    code, doc = lab_results(tmp_path, *documents(tmp_path, fail="retransmit"))
    assert (code, doc["verdict"], doc["score"]["earned"]) == (1, "fail", 15)


@needs_labkit
def test_a_missing_verdict_is_void_not_a_failure(tmp_path: Path) -> None:
    code, doc = lab_results(tmp_path, *documents(tmp_path, drop="sync-accuracy"))
    assert (code, doc["verdict"]) == (3, "void")
    assert "sync-accuracy" in doc["infrastructure_error"]["text"]
    assert not [c for c in doc["checks"] if c["passed"] is False]
    code, doc = lab_results(tmp_path, "--checks", str(tmp_path / "nothing.json"),
                            "--native", str(tmp_path / "native.json"))
    assert (code, doc["verdict"]) == (3, "void")


@needs_labkit
def test_the_validators_own_void_is_reported(tmp_path: Path) -> None:
    args = documents(tmp_path, void={"text": "n7 is gone", "t": 3.0, "events": ["x"]})
    code, doc = lab_results(tmp_path, *args)
    assert (code, doc["infrastructure_error"]["text"]) == (3, "n7 is gone")
    code, doc = lab_results(tmp_path, "--void", "Renode stopped")
    assert (code, doc["infrastructure_error"]["text"]) == (3, "Renode stopped")


@needs_labkit
def test_a_failed_build_is_a_failure(tmp_path: Path) -> None:
    code, doc = lab_results(tmp_path, *documents(tmp_path)[2:], "--build-failed")
    assert (code, doc["verdict"], doc["build"]["ok"]) == (1, "fail", False)


def test_scenario_yaml_lists_the_checks_of_the_report() -> None:
    text = (s.TOOLS / "lab_results.py").read_text()
    ids = re.findall(r'^    "([a-z0-9-]+)": \($', text, re.M) + ["build"]
    assert set(cc.CHECKS) | {"native-tests", "build"} == set(ids)
    listed = re.findall(r"^  - ([a-z0-9-]+)$",
                        (ROOT / "scenario.yaml").read_text().split("checks:")[1], re.M)
    assert sorted(listed) == sorted(ids)


def test_the_statement_names_every_check_with_its_weight_and_every_evidence_field() -> None:
    source = (s.TOOLS / "lab_results.py").read_text()
    weights = set(re.findall(r'"([a-z0-9-]+)": \(\s*"([a-z]+)", (\d)', source))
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
              "at most 15 bytes": cc.STATION_FRAME_MAX == 15, "below 50 ug": cc.RMS_FLAT_UG == 50,
              "within 20 % of the RMS": cc.RMS_TOL == 0.2, "compared from 25 s on":
              cc.RMS_FROM_US == 25_000_000, "first 10 s after boot":
              cc.HEALTH_DELAY_US == 10_000_000, "at most **3** retransmissions":
              cc.MAX_RETRANSMITS == 3, "40 consecutive beacons": draw_run.F5_SKIPS == 40}
    assert not [phrase for phrase, right in limits.items() if not right or phrase not in text]


# --- run_station.sh ---------------------------------------------------------------------------

# A pid namespace as well: the harness kills every process of uid 65534 that it can see.
UNSHARE = ["unshare", "--user", "--map-root-user", "--map-auto", "--pid", "--fork",
           "--mount-proc"]


def namespace_works() -> bool:
    if not (shutil.which("unshare") and shutil.which("setpriv") and shutil.which("make")
            and shutil.which("cc")):
        return False
    probe = subprocess.run([*UNSHARE, "setpriv", "--reuid=65534", "--regid=65534",
                            "--clear-groups", "true"], capture_output=True, check=False)
    return probe.returncode == 0


needs_ns = pytest.mark.skipif(not namespace_works(), reason="no user namespace with uid 65534")


@pytest.fixture()
def harness(tmp_path: Path) -> Path:
    """Stand-ins: west writes an ELF header (and tries what a hostile CMakeLists would try);
    renode writes n7's log of a correct run for the event it finds."""
    base = Path("/tmp") / f"qn-flow-{os.getpid()}-{tmp_path.name}"
    base.mkdir()
    bin_dir = base / "bin"
    bin_dir.mkdir()
    (bin_dir / "west").write_text(textwrap.dedent(f"""\
        #!/bin/sh
        id -u > "$HOME/uid"
        ls {base}/work/run > "$HOME/peek" 2>&1
        [ ! -e {base}/fail-build ] || {{ echo "main.c:1: error: no"; exit 1; }}
        while [ "$1" != -d ]; do shift; done
        mkdir -p "$2/zephyr" && printf '\\177ELF' > "$2/zephyr/zephyr.elf"
        sleep 300 >/dev/null 2>&1 &
        """))
    (bin_dir / "renode").write_text(textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        sys.path[:0] = [{str(Path(__file__).parent)!r}]
        from pathlib import Path
        import test_verdict_flow as flow
        run = Path({str(base)!r}) / "work/run"
        if (run.parent.parent / "no-renode").exists():
            sys.exit(5)
        lines = flow.good(run, flow.cc.load_truth(run / "truth.json"))
        (run / "n7.log").write_text("\\n".join(lines) + "\\n")
        """))
    (bin_dir / "time").write_text('#!/bin/sh\nshift 3\nexec "$@"\n')  # -v -o FILE
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    (base / "n7.elf").write_bytes(b"\x7fELF")
    base.chmod(0o755)
    yield base
    subprocess.run([*UNSHARE, "rm", "-r", str(base)], check=False)


def run_station(base: Path, station: Path, seed: str = "3") -> subprocess.CompletedProcess:
    # python of the caller first: renode's stand-in needs pytest
    env = {**os.environ, "PATH": f"{base}/bin:{Path(sys.executable).parent}:{os.environ['PATH']}",
           "QN_WORK": f"{base}/work", "STATION_DIR": str(station), "QN_N7_ELF": f"{base}/n7.elf",
           "WEST_PYTHON": f"{base}/bin/west", "QN_RENODE_MODE": "closed",
           "QN_TIME": f"{base}/bin/time"}
    return subprocess.run([*UNSHARE, "bash", str(s.TOOLS / "run_station.sh"), seed], env=env,
                          capture_output=True, text=True, check=False)


@needs_ns
@pytest.mark.skipif(not (ROOT / "reference/station").is_dir(), reason="no reference here")
def test_run_station_order_isolation_and_exit_status(harness: Path) -> None:
    done = run_station(harness, ROOT / "reference/station")
    assert done.returncode == 0, done.stderr[-3000:]
    work = harness / "work"
    assert json.loads((work / "native.json").read_text())["passed"]
    read = lambda name: subprocess.run([*UNSHARE, "cat", str(work / name)],  # noqa: E731
                                       capture_output=True, text=True, check=True).stdout
    assert read("user/home/uid").strip() == "65534"
    assert "ermission denied" in read("user/home/peek")
    assert done.stderr.index("build station") < done.stderr.index("draw the run")

    (harness / "no-renode").touch()
    done = run_station(harness, ROOT / "reference/station")
    assert done.returncode == 3 and "status 5" in (work / "void.txt").read_text()

    (harness / "fail-build").touch()
    done = run_station(harness, ROOT / "firmware")
    assert done.returncode == 4 and "    | main.c:1: error: no" in done.stderr
    assert not json.loads((work / "native.json").read_text())["passed"]
