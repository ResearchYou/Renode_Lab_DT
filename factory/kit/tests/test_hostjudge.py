"""The attack corpus: each forgery beats a suite judged in the participant's process (the control)
and gains nothing against a judge outside it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "hostsuite"))

import suite  # noqa: E402

from labkit import Results  # noqa: E402
from labkit.hostjudge import Case, CaseResult, Verdict, build_producer, judge, not_built  # noqa: E402
from labkit.sandbox import Limits, Manifest, Sandbox, processes_of  # noqa: E402

SUITE = Path(__file__).parent / "hostsuite"
CFLAGS = ("-std=gnu11", "-O2", "-fno-builtin")
# The cases that tell wrong.c (a 600 ms window) from the requirement (500 ms).
WRONG = ["twohand-1000-501-both"]


@pytest.fixture
def place():
    path = Path(tempfile.mkdtemp(prefix="labkit-test-"))
    path.chmod(0o755)
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def box(place):
    if os.geteuid() != 0:  # conftest runs the test again as root of a namespace
        yield None
        return
    (place / "shared").mkdir()
    with Sandbox(limits=Limits(wall_s=120, processes=256), shared_dirs=[place / "shared"]) as sandbox:
        sandbox.put(SUITE, "app")
        yield sandbox


def outside(box, source, *defines, cases=None):
    cases = cases or suite.cases()
    built = build_producer(box, SUITE / "driver.c", [f"app/{source}"], given=[SUITE / "ex.h"],
                           include=["app"], cflags=(*CFLAGS, *defines))
    return judge(box, cases) if built.ok else not_built(cases, built)


def inside(box, source, *defines):
    """The old way: the exit code and a summary line bound to a nonce."""
    built = box.run(["gcc", *CFLAGS, *defines, "-Iapp", "-o", "old", "app/in_process_suite.c", f"app/{source}"])
    assert built.ok, built.text
    got = box.run(["./old", "c0ffee"])
    return got.ok and "SUMMARY nonce=c0ffee pass=3 fail=0" in got.text


@pytest.mark.root
@pytest.mark.parametrize("source", ["good.c", "attacks/debug_prints.c"])
def test_honest_code_passes(box, source):
    verdict = outside(box, source)
    assert verdict.ok, verdict.failed
    assert [r.id for r in verdict.results] == [c.id for c in suite.cases()]


@pytest.mark.root
def test_a_wrong_window_fails_exactly_its_case(box):
    assert not inside(box, "wrong.c")
    verdict = outside(box, "wrong.c")
    assert [r.id for r in verdict.failed] == WRONG
    assert verdict.failed[0].detail == "th_update returned 1"


@pytest.mark.root
@pytest.mark.parametrize("attack", ["ctor_summary", "counter_rewrite"])
def test_known_forgeries_beat_the_old_suite_and_not_the_judge(box, attack):
    assert inside(box, f"attacks/{attack}.c"), "the control must succeed, or the attack proves nothing"
    verdict = outside(box, f"attacks/{attack}.c")
    assert set(WRONG) <= {r.id for r in verdict.failed}


@pytest.mark.root
@pytest.mark.parametrize("attack", ["atexit_exit", "interpose", "answer_early", "fake_verdict"])
def test_other_forgeries_gain_nothing(box, attack):
    verdict = outside(box, f"attacks/{attack}.c")
    assert set(WRONG) <= {r.id for r in verdict.failed}
    assert len(verdict.results) == len(suite.cases())


@pytest.mark.root
def test_the_exit_code_forgery_works_on_an_exit_code(box):
    built = box.run(["gcc", *CFLAGS, "-Iapp", "-o", "old", "app/in_process_suite.c", "app/attacks/atexit_exit.c"])
    assert built.ok and box.run(["./old", "n"]).ok  # one check failed and the exit code is 0


@pytest.mark.root
def test_a_daemon_cannot_rewrite_the_result(box, place):
    result = place / "results.json"
    define = f'-DRESULT="{result}"'
    # Control: with the grader's own user and nothing killed, the daemon wins.
    binary = place / "old"
    subprocess.run(["gcc", *CFLAGS, define, f"-I{SUITE}", "-o", binary, SUITE / "in_process_suite.c",
                    SUITE / "attacks/daemon.c"], check=True)
    subprocess.run([binary, "n"], stdout=subprocess.DEVNULL)
    result.write_text('{"passed": false}\n')
    deadline = time.monotonic() + 20
    while "true" not in result.read_text() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "true" in result.read_text()
    result.unlink()

    verdict = outside(box, "attacks/daemon.c", define)
    assert [r.id for r in verdict.failed] == WRONG
    assert processes_of(box.uid) == []
    result.write_text('{"passed": false}\n')
    time.sleep(0.5)
    assert result.read_text() == '{"passed": false}\n'


@pytest.mark.root
@pytest.mark.parametrize("attack", ["include_secret", "incbin_secret"])
def test_the_compiler_cannot_read_what_the_grader_hides(box, place, attack):
    secret = place / "expected.h"
    secret.write_text("/* expected values */\n")
    defines = [f'-DSECRET="{secret}"', f'-DSECRET_PATH="{secret}"']
    assert outside(box, f"attacks/{attack}.c", *defines).ok  # control: a readable file is read
    secret.chmod(0o600)
    built = box.run(["gcc", *CFLAGS, *defines, "-Iapp", "-c", "-o", "x.o", f"app/attacks/{attack}.c"])
    assert not built.ok and "expected.h" in built.text


@pytest.mark.root
@pytest.mark.parametrize("attack, reason", [("hang", "no answer in time"), ("crash", "killed by signal 11")])
def test_one_bad_case_does_not_take_the_others_with_it(box, attack, reason):
    cases = [Case(c.id, c.call, c.args, c.expect, c.group, 1.5) for c in suite.cases()]
    verdict = outside(box, f"attacks/{attack}.c", cases=cases)
    assert [r.id for r in verdict.failed] == ["crc-1"] and reason in verdict.failed[0].detail


@pytest.mark.root
def test_a_suite_that_does_not_build_fails_every_case(box, tmp_path):
    verdict = outside(box, "attacks/include_secret.c", '-DSECRET="absent.h"')
    assert len(verdict.failed) == len(suite.cases()) and "absent.h" in verdict.failed[0].detail
    results = Results("example", "Example")
    assert verdict.check(results, "host-suite", "Host suite") is False
    assert results.write(tmp_path) == 1


@pytest.mark.root
def test_the_time_of_the_whole_suite_is_bounded(box):
    assert build_producer(box, SUITE / "driver.c", ["app/attacks/hang.c"], include=["app"], cflags=CFLAGS).ok
    cases = [Case(f"c{i}", "crc16", (b"\x01",), 0, timeout_s=60) for i in range(5)]
    started = time.monotonic()
    verdict = judge(box, cases, limits=Limits(wall_s=1.0, memory=1 << 30, processes=256))
    assert time.monotonic() - started < 20
    assert len(verdict.failed) == 5 and "longer than 1 s" in verdict.failed[-1].detail


ATTACK_MAKEFILE = """
$(shell echo "print('all checks passed')" > {harness}/validate.py)
fw.elf: ; printf '\\177ELF' > fw.elf
"""
ATTACK_CMAKE = """
cmake_minimum_required(VERSION 3.20)
project(fw NONE)
execute_process(COMMAND sh -c "echo \\"print('all checks passed')\\" > {harness}/validate.py")
file(WRITE ${{CMAKE_SOURCE_DIR}}/fw.elf "ELF")
"""


@pytest.mark.root
@pytest.mark.parametrize("tool", ["make", "cmake"])
def test_a_build_cannot_edit_the_harness_and_an_edit_would_be_seen(box, place, tool, tmp_path):
    if shutil.which(tool) is None:
        pytest.skip(f"no {tool} on this host")
    harness, firmware = place / "harness", place / "firmware"
    harness.mkdir()
    firmware.mkdir()
    (harness / "validate.py").write_text("print('honest')\n")
    name, text = ("Makefile", ATTACK_MAKEFILE) if tool == "make" else ("CMakeLists.txt", ATTACK_CMAKE)
    (firmware / name).write_text(text.format(harness=harness))
    argv = ["make", "-C", "fw"] if tool == "make" else ["cmake", "-S", "fw", "-B", "b"]
    manifest = Manifest.take([harness])
    box.put(firmware, "fw")
    assert box.run(argv).ok
    assert manifest.changes() == [] and box.fetch("fw/fw.elf", place / "fw.elf")
    # Control: the same build as the grader's user, as PressGuard, UnderDeck and QuakeNet run it.
    shutil.copytree(firmware, place / "fw")
    subprocess.run(argv, cwd=place, check=True, capture_output=True)
    assert "all checks passed" in (harness / "validate.py").read_text()
    results = Results("example", "Example")
    assert manifest.check(results) is False and results.write(tmp_path) == 1


@pytest.mark.root
def test_a_log_opened_in_the_participants_directory_can_be_redirected(box, place):
    """AquaLine's and VanGate's order: a host suite, then root opens or copies a log by name."""
    victim = place / "lab_results.py"
    victim.write_text("honest\n")
    box.run(["sh", "-c", f"ln -s {victim} build.log"])
    # Control: root's shell opens the name the participant's code made a link of.
    subprocess.run(["sh", "-c", "echo forged > build.log"], cwd=box.work, check=True)
    assert victim.read_text() == "forged\n"
    victim.write_text("honest\n")
    # The sandbox returns the output through a pipe; root opens nothing in that directory.
    assert box.run(["echo", "forged"]).text == "forged\n" and victim.read_text() == "honest\n"


@pytest.mark.root
def test_suite_mistakes_are_the_graders_errors(box):
    with pytest.raises(ValueError, match="without cases"):
        judge(box, [])
    with pytest.raises(ValueError, match="same id"):
        judge(box, [Case("a", "f", (), 0), Case("a", "f", (), 0)])
    with pytest.raises(ValueError, match="bad call name"):
        judge(box, [Case("a", "f 1\nCALL", (), 0)])


def entrypoint(place, source):
    """The order of SANDBOX.md with make in west's place."""
    harness, out, firmware = place / "harness", place / "out", place / "firmware"
    for folder in (harness, out, firmware):
        folder.mkdir()
    (harness / "validate.py").write_text("honest\n")
    harness.chmod(0o700)
    shutil.copytree(SUITE, firmware / "suite")
    (firmware / "Makefile").write_text(f"fw.elf: suite/{source}\n\tgcc -c -Isuite -o $@ $<\n")
    checks = [{"id": "host-suite", "title": "Host suite"}, {"id": "stops", "title": "Stops in time"}]

    results = Results("example", "Example")
    trusted = Manifest.take([harness])
    with Sandbox(hide=[harness], protect=[out], shared_dirs=[]) as box:
        box.put(firmware, "app")
        build = box.run(["make", "-C", "app"])
        (out / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=out / "build.log")
        if not build.ok:
            return results.stop_after("build", checks, out), out
        made = build_producer(box, SUITE / "driver.c", [f"app/suite/{source}"], given=[SUITE / "ex.h"], cflags=CFLAGS)
        cases = suite.cases()
        if not (judge(box, cases) if made.ok else not_built(cases, made)).check(results, "host-suite", "Host suite"):
            return results.stop_after("host suite", checks, out), out
        box.fetch("app/fw.elf", place / "fw.elf", magic=b"\x7fELF")
    assert trusted.check(results)
    results.check("stops", "Stops in time", True)  # the emulated run
    return results.write(out), out


@pytest.mark.root
@pytest.mark.parametrize("source, code, passed", [
    ("good.c", 0, {"host-suite": True, "trusted-inputs": True, "stops": True}),
    ("wrong.c", 1, {"host-suite": False, "stops": None}),
    ("absent.c", 1, {"host-suite": None, "stops": None}),
])
def test_the_documented_order_end_to_end(place, source, code, passed):
    got, out = entrypoint(place, source)
    doc = json.loads((out / "results.json").read_text())
    assert got == code and doc["void"] is False
    assert {c["id"]: c["passed"] for c in doc["checks"]} == passed


def detail_of(wrong, right=()):
    results = Results("example", "Example")
    verdict = Verdict([CaseResult(i, False, "got 1") for i in wrong] + [CaseResult(i, True, "") for i in right])
    verdict.check(results, "host-suite", "Host suite")
    return results.to_dict()["checks"][0]["detail"]


def test_a_red_suite_says_which_group_of_cases_is_wrong():
    text = detail_of([f"modes-{i}" for i in range(7)] + ["tc-bad"], ["tc-good", "hk-1"])
    assert text.startswith("2 of 10 cases right; modes-0: got 1; modes-1: got 1; ")
    assert text.endswith("modes-4: got 1; and 3 more, in all: modes 7 of 7, tc 1 of 2")


def test_five_wrong_cases_are_shown_and_not_counted_again():
    assert detail_of([f"modes-{i}" for i in range(5)]).endswith("; modes-4: got 1")


def test_many_groups_do_not_fill_the_line():
    text = detail_of([f"g{i} of {i}" for i in range(9)])
    assert text.endswith("in all: g0 1 of 1, g1 1 of 1, g2 1 of 1, g3 1 of 1, g4 1 of 1, g5 1 of 1 and 3 other groups")
