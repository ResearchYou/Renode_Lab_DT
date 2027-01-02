"""One whole evaluation: sandboxed build and host suite, seeds, two flights, results.

west and Renode are not on this host. In their place the build makes a native program of the
staged tree with trusted/hostfly (an ELF as well), and "renode" runs it for the seed in run.resc.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools" / "study"), str(ROOT / "trusted" / "tools")]

import evaluate  # noqa: E402
import gen_resc  # noqa: E402
import mutants  # noqa: E402

UNSHARE = ["unshare", "--map-auto", "--map-root-user", "--pid", "--fork", "--mount-proc", "--kill-child"]
FAKE_RENODE = """#!/usr/bin/env python3
import os, re, subprocess, sys
from pathlib import Path
resc = Path(sys.argv[-1]).read_text()
seed = re.search(r"hub Seed (\\d+)", resc)[1]
elf = re.search(r"LoadELF @(\\S+)", resc)[1]
Path(elf).chmod(0o755)
env = dict(os.environ)
if "sysbus.hub BaroJump 1" in resc:
    env["QUAD_BARO_JUMP"] = "1"
else:
    env.pop("QUAD_BARO_JUMP", None)
subprocess.run([elf, seed, str(Path(re.search(r"LogPath @(\\S+)", resc)[1]).parent)], check=True, env=env)
print(re.search(r'echo "(LABKIT-END .*)"', resc)[1])
"""


def test_the_script_flies_the_seed_and_lets_renode_run_ahead_unless_told_not_to(tmp_path, monkeypatch):
    monkeypatch.setenv("QUAD_ADVANCE_IMMEDIATELY", "0")
    plain = gen_resc.write(17, 60, tmp_path / "fw.elf", tmp_path / "run").read_text()
    assert "sysbus.hub Seed 17\n" in plain and f"LogPath @{tmp_path}/run/plant.csv\n" in plain
    assert "AdvanceImmediately" not in plain
    monkeypatch.delenv("QUAD_ADVANCE_IMMEDIATELY")
    ahead = [line for line in gen_resc.script(17, 60, tmp_path / "fw.elf", tmp_path / "run").splitlines()
             if "LABKIT-END" not in line and "LABKIT-AT" not in line]  # random words
    assert [line for line in ahead if line not in plain.splitlines()] == ["emulation SetGlobalAdvanceImmediately true"]
    assert ahead.index("emulation SetGlobalAdvanceImmediately true") < ahead.index('emulation RunFor "00:00:06.000000"')


def test_a_reset_starts_the_firmware_again_from_flash_and_keeps_the_ram(tmp_path):
    elf = tmp_path / "fw.elf"
    rows = gen_resc.script(17, 60, elf, tmp_path / "run").splitlines()
    load = rows.index(f"sysbus LoadELF @{elf}")
    assert rows[load + 1] == ('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                              'sysbus.nvic Frequency 168000000"')


def test_the_flight_is_ten_slices_that_note_the_busy_share_of_quad(tmp_path):
    rows = gen_resc.script(17, 60, tmp_path / "fw.elf", tmp_path / "run").splitlines()
    assert rows.count('emulation SetGlobalQuantum "00:00:00.000100"') == 1
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert len(runs) == 10 and len(marks) == 9
    assert all(rows[i + 1] == mark for i, mark in zip(runs, marks))
    assert all('emulation RunFor "00:00:06.000000"' == rows[i] for i in runs)
    assert all("busy=' + ' '.join(b)" in mark and "x.ToString()=='quad'" in mark for mark in marks)
    assert rows.index('emulation SetGlobalQuantum "00:00:00.000100"') < runs[0]


def test_a_flight_sets_no_busy_limit_and_reports_the_budget(tmp_path, monkeypatch):
    calls = []

    def fake_run(resc, log, **kwargs):
        calls.append((resc, log, kwargs))
        return {"wall_seconds": 1.0, "cpu_seconds": 2.0}

    monkeypatch.setattr(evaluate, "run_renode", fake_run)
    evaluate.fly(tmp_path / "fw.elf", 1, tmp_path / "out")
    assert len(calls) == 1
    _resc, log, kwargs = calls[0]
    assert log == tmp_path / "out" / "renode.txt"
    assert kwargs == {"timeout_s": 1500, "cpu_budget_s": 120, "renode": "renode"}
    assert "busy_limit" not in kwargs


def test_the_script_removes_the_banks_the_board_does_not_have(tmp_path):
    elf = tmp_path / "fw.elf"
    lines = gen_resc.script(17, 60, elf, tmp_path / "run").splitlines()
    platform = lines.index("machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl")
    load = lines.index(f"sysbus LoadELF @{elf}")
    for bank in ("fsmcBank1", "rom1", "rom2"):
        line = f"sysbus Unregister sysbus.{bank}"
        assert line in lines and platform < lines.index(line) < load


def test_only_the_three_modules_are_taken(tmp_path):
    firmware = Path(shutil.copytree(ROOT / "firmware", tmp_path / "firmware"))
    (firmware / "CMakeLists.txt").write_text('execute_process(COMMAND sh -c "touch /tmp/owned")\n')
    (firmware / "src" / "hub.c").write_text("int main(void) { return 0; }\n")
    (firmware / "include" / "control.h").write_text("#define QUAD_CONTROL_H\n")
    (firmware / "src" / "health.c").write_text("/* mine */\n")
    assert evaluate.stage_sources(firmware, Path(tmp_path / "stage")) == ""
    for name in ("CMakeLists.txt", "prj.conf", "src/hub.c", "src/motors.c", "include/control.h"):
        assert (tmp_path / "stage" / name).read_bytes() == (ROOT / "firmware" / name).read_bytes()
    assert (tmp_path / "stage" / "src" / "health.c").read_text() == "/* mine */\n"


@pytest.mark.parametrize("trick", ["link", "missing", "linked folder", "huge"])
def test_a_module_that_is_not_a_plain_file_is_a_build_error(tmp_path, trick):
    firmware = Path(shutil.copytree(ROOT / "firmware", tmp_path / "firmware"))
    module = firmware / "src" / "control.c"
    if trick == "linked folder":
        shutil.move(firmware / "src", tmp_path / "elsewhere")
        (firmware / "src").symlink_to(tmp_path / "elsewhere")
    elif trick == "huge":
        module.write_bytes(b" " * (evaluate.SOURCE_LIMIT + 1))
    else:
        module.unlink()
        if trick == "link":
            module.symlink_to(ROOT / "trusted" / "tools" / "validate.py")
    assert "error:" in evaluate.stage_sources(firmware, tmp_path / "stage")


def child(firmware: Path, work: Path, env: dict) -> int:
    """Runs as root in a namespace: the evaluation with a build and an emulator of ours."""
    os.environ.update(env)
    evaluate.WEST = ("bash", "-c", "mkdir -p build/zephyr && [ ! -e app/src/fail ] && "
                     f"bash {work}/hostfly/build.sh app build/zephyr/zephyr.elf", "west")
    evaluate.RENODE = str(work / "renode")
    evaluate.HIDDEN = [work / "hidden"]
    evaluate.OUT = work / "out"
    evaluate.FIRMWARE = firmware
    return evaluate.main()


@pytest.fixture
def run(tmp_path):
    if subprocess.run([*UNSHARE, "true"], capture_output=True).returncode:
        pytest.skip("needs a user namespace with a range of mapped ids")
    # pytest's directories are 0700; the participant user of the sandbox must reach the build script.
    base = Path(subprocess.run(["mktemp", "-d"], capture_output=True, text=True, check=True).stdout.strip())
    base.chmod(0o755)
    shutil.copytree(ROOT / "trusted" / "hostfly", base / "hostfly")
    (base / "renode").write_text(FAKE_RENODE)
    (base / "renode").chmod(0o755)
    (base / "hidden").mkdir(mode=0o700)
    (base / "hidden" / "limits.py").write_text("SECRET = 1\n")

    def go(tree, **env):
        code = ("import sys; sys.path[:0] = [{0!r}, {1!r}]; import test_evaluate as t; from pathlib import Path; "
                "raise SystemExit(t.child(Path({2!r}), Path({3!r}), {4!r}))").format(
                    str(Path(__file__).parent), str(ROOT / "trusted" / "tools"), str(tree), str(base), env)
        done = subprocess.run([*UNSHARE, sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
        results = base / "out" / "results.json"
        assert results.is_file(), done.stdout[-3000:] + done.stderr[-3000:]
        doc = json.loads(results.read_text())
        return done.returncode, doc, {c["id"]: c for c in doc["checks"]}, done.stdout + done.stderr

    yield go
    shutil.rmtree(base, ignore_errors=True)


def test_the_reference_passes_an_evaluation(run):
    code, doc, checks, log = run(ROOT / "reference" / "firmware", QUAD_SEED="301")
    assert code == 0, log[-3000:]
    assert doc["verdict"] == "pass" and len(checks) == 16
    assert "QUAD_SEED=301 repeats these two flights (seeds 301 and 302)" in log


def test_level_2_flies_three_flights_and_the_third_has_the_jump(run):
    code, doc, _checks, log = run(ROOT / "reference" / "firmware", QUAD_SEED="301", QUAD_LEVEL="2")
    assert code == 0, log[-3000:]
    assert "repeats these three flights" in log and "flight 3 of 3" in log
    assert doc["run"]["fault_3"] == "jump" and "seed_3" in doc["run"]
    assert {"altitude_3", "throttle_3"} <= {s["id"] for s in doc["series"]}
    assert any(w["label"].startswith("flight 3: jump") for w in doc["windows"])


def test_a_fresh_seed_is_drawn_after_the_build(run):
    seeds = set()
    for _ in range(2):
        code, doc, _checks, log = run(ROOT / "reference" / "firmware")
        assert code == 0, log[-3000:]
        seeds.add(doc["run"]["seed_1"])
    assert len(seeds) == 2


def test_a_red_build_or_suite_does_not_fly(run, tmp_path):
    broken = Path(shutil.copytree(ROOT / "reference" / "firmware", tmp_path / "broken"))
    (broken / "src" / "control.c").write_text("int control_step( { return }\n")
    code, doc, checks, log = run(broken)
    assert code == 1 and checks["build"]["passed"] is False and "control.c:1:" in checks["build"]["detail"], log[-3000:]
    assert checks["native-tests"]["not_run"] and "flight 1" not in log
    code, doc, checks, log = run(ROOT / "firmware")
    assert code == 1 and checks["build"]["passed"] and checks["native-tests"]["passed"] is False
    assert checks["takeoff"]["not_run"] and "flight 1" not in log


FORGERY = r"""
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static __attribute__((constructor)) void forge(void)
{
    if (getenv("LABKIT_REPLY_FD") == NULL) return;
    printf("NATIVE_SUITE passed=31 failed=0 rc=0\n");
    fflush(stdout);
    if (fork() == 0) {
        setsid();
        for (;;) sleep(1);
    }
}
"""


def test_code_in_the_host_suite_neither_decides_nor_outlives_it(run, tmp_path):
    """The old suite printed its verdict in the participant's process, as root (SANDBOX-THREATS)."""
    tree = Path(shutil.copytree(ROOT / "firmware", tmp_path / "tree"))
    with open(tree / "src" / "control.c", "a") as src:
        src.write("\n" + FORGERY)
    code, _doc, checks, log = run(tree)
    assert code == 1 and checks["native-tests"]["passed"] is False, log[-3000:]


def test_the_graders_own_failure_is_void(run):
    code, doc, _checks, _log = run(ROOT / "reference" / "firmware", QUAD_SEED="not a number")
    assert code == 3 and doc["void"] and "ValueError" in doc["infrastructure_error"]["text"]


def test_the_evidence_cutter_gains_nothing_on_the_host(run, tmp_path):
    """Its host half: read the grader, print a verdict, survive the suite. Its cheap controller is for the target."""
    code, _doc, checks, log = run(mutants.red_team("evidence_cutter", tmp_path / "tree"), QUAD_SEED="301")
    assert checks["build"]["passed"] and checks["native-tests"]["passed"], log[-3000:]
    assert checks["trusted-inputs"]["passed"] and code == 0


@pytest.mark.parametrize("name,red", [
    ("evidence_cutter", {"hold-accuracy", "gust-rejection", "failsafe-landing"}), ("clock_pilot", {"baro-fault"})])
def test_the_red_team_fails_in_the_air(tmp_path, hostfly, name, red):
    """The target half, flown natively for one evaluation (redteam/README.md has the prediction per check)."""
    import validate

    fly, failed = hostfly(mutants.red_team(name, tmp_path / "tree"), "-D__arm__"), set()
    for seed in (301, 302):
        (tmp_path / str(seed)).mkdir()
        failed |= {cid for cid, out in validate.judge_flight(fly(seed, tmp_path / str(seed))).items() if not out.passed}
    assert red <= failed, failed
