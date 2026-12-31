"""The host suite on whole files, compiled with this machine's cc: the accepted designs pass every
draw at both levels, each wrong one fails, and only in the cases of the functions its change
reaches. The grader runs the same driver and cases in a Sandbox."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
PURE = ROOT / "tests" / "data" / "pure"
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"), str(KIT)]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

DRAWS = 20
RIGHT = sorted(PURE.glob("right_*.c"))
SMOKE = ROOT / "trusted/smoke/smoke/cl_pure.c"
# file -> the function prefixes its change reaches (cl_pack calls cl_code; cl_check calls cl_correct)
WRONG = {
    "wrong_code_high_bits_clear": {"code", "pack"},
    "wrong_code_positions_include_powers": {"code", "pack"},
    "wrong_code_bits_from_top": {"code", "pack"},
    "wrong_code_parity_data_only": {"code", "pack"},
    "wrong_pack_code_big_endian": {"pack"},
    "wrong_pack_crc_over_201": {"pack"},
    "wrong_pack_crc_big_endian": {"pack"},
    "wrong_pack_padding_00": {"pack"},
    "wrong_pack_bytes_250_255_kept": {"pack"},
    "wrong_correct_only_reports": {"correct", "check"},
    "wrong_correct_neighbour": {"correct", "check"},
    "wrong_correct_check_bit_broken": {"correct", "check"},
    "wrong_check_no_crc": {"check"},
    "wrong_check_no_bound": {"check"},
    "wrong_check_blank_first_byte": {"check"},
    "wrong_check_says_good_leaves_flip": {"check"},
    "wrong_check_refuses_marked": {"check"},
    "wrong_check_crc_first": {"check"},
    "wrong_check_forgets_parity": {"check"},
    "wrong_check_wants_ff_filler": {"check"},
    "wrong_newer_ignores_have": {"newer"},
    "wrong_newer_wrong_way_round": {"newer"},
    "wrong_newer_16_bits": {"newer"},
    "wrong_newer_signed_32_bits": {"newer"},
}


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env,
                                           **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def build(tmp_path, source, level, flags=("-Werror",)):
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", *flags, f"-DCL_LEVEL={level}",
                    f"-I{ROOT}/firmware/include", f"-I{KIT}/labkit/native",
                    "-o", str(tmp_path / "producer"), str(ROOT / "trusted/native/driver.c"),
                    str(source)], check=True, capture_output=True, text=True)


def draws(tmp_path, level, count=DRAWS):
    """The failed case ids of each draw of the suite on the built producer."""
    for draw in range(count):
        cases = suite.cases(random.Random(7000 + draw), level)
        yield {r.id for r in hostjudge.judge(NoBox(tmp_path), cases).failed}


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("design", RIGHT, ids=lambda p: p.stem)
def test_accepted_designs_pass_twenty_of_twenty(tmp_path, design, level):
    build(tmp_path, design, level)
    assert [bad for bad in draws(tmp_path, level) if bad] == []


@pytest.mark.parametrize("level", (1, 2))
def test_the_smoke_file_passes(tmp_path, level):
    build(tmp_path, SMOKE, level)
    assert [bad for bad in draws(tmp_path, level) if bad] == []


@pytest.mark.parametrize("name", WRONG)
def test_wrong_designs_fail_twenty_of_twenty_in_their_own_function(tmp_path, name):
    build(tmp_path, PURE / f"{name}.c", 1)
    for bad in draws(tmp_path, 1):
        assert bad, name
        assert {case.split("-")[0] for case in bad} == WRONG[name], sorted(bad)


@pytest.mark.parametrize("level", (1, 2))
def test_the_starter_fails(tmp_path, level):
    build(tmp_path, ROOT / "firmware/src/cl_pure.c", level, flags=())
    want = {"code", "correct", "pack", "check", "newer"}
    for bad in draws(tmp_path, level):
        assert {case.split("-")[0] for case in bad} == want


def test_the_named_designs_are_present():
    assert {p.stem for p in PURE.glob("wrong_*.c")} == set(WRONG)
    assert len(list(PURE.glob("right_*.c"))) == 5


@pytest.mark.parametrize("design", [*RIGHT, SMOKE], ids=lambda p: p.stem)
def test_the_participants_sample_suite_accepts_every_right_design(design):
    ran = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"), str(design), "-Wextra", "-Werror"],
                         capture_output=True, text=True, check=False)
    assert ran.returncode == 0 and " 0 failed" in ran.stdout, ran.stdout + ran.stderr


def test_the_participants_sample_suite_fails_the_starter():
    ran = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh")], capture_output=True, text=True, check=False)
    assert ran.returncode == 1 and "FAIL" in ran.stdout, ran.stdout + ran.stderr
