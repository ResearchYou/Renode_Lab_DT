"""The host suite on whole files, compiled with this machine's cc: the five right designs and the
smoke's file pass every draw, each wrong one fails 20 of 20 draws, and only in the groups of the
functions its change reaches. The grader runs the same driver and cases in a Sandbox."""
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
SMOKE = ROOT / "trusted/smoke/smoke/sg_pure.c"
DG = {"dgram_length", "dgram_header", "dgram_bits", "dgram_out"}
WRONG = {
    "wrong_crc_no_final_inversion": {"crc"} | DG,
    "wrong_crc_over_48": {"crc"} | DG,
    "wrong_crc_little_endian_field": DG,
    "wrong_length_not_checked": {"dgram_length"},
    "wrong_length_at_least_48": {"dgram_length"},
    "wrong_version_not_checked": {"dgram_header"},
    "wrong_magic_little_endian": DG,
    "wrong_source_0_accepted": {"dgram_header"},
    "wrong_source_5_accepted": {"dgram_header"},
    "wrong_number_little_endian": {"dgram_out"},
    "wrong_parser_one_frame_a_call": {"parser_frames"},
    "wrong_parser_forgets_partial": {"parser_frames", "parser_two"},
    "wrong_parser_ping_as_4_bytes": {"parser_frames", "parser_two"},
    "wrong_parser_shared_static": {"parser_two"},
    "wrong_filter_last_only": {"filter_repeat"},
    "wrong_filter_no_source": {"filter_first"},
    "wrong_filter_inverted": {"filter_first", "filter_repeat"},
    "wrong_queue_drop_newest": {"queue_push"},
    "wrong_queue_refuses_when_full": {"queue_push"},
    "wrong_queue_depth_8": {"queue_push"},
    "wrong_queue_depth_100": {"queue_push"},
    "wrong_queue_never_says_dropped": {"queue_push"},
    "wrong_queue_pop_wrong_end": {"queue_push", "queue_pop"},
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


def build(tmp_path, source, flags=("-Wextra", "-Werror")):
    work = tmp_path / Path(source).stem
    work.mkdir(parents=True, exist_ok=True)
    (work / "design.c").write_bytes(Path(source).read_bytes())
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", *flags,
                    f"-I{work}", f"-I{KIT}/labkit/native",
                    f"-I{ROOT}/firmware/include", f"-I{ROOT}/firmware/src",
                    "-o", str(work / "producer"), str(ROOT / "trusted/native/driver.c")],
                   check=True, capture_output=True, text=True)
    return work


def draws(work, level, count=DRAWS):
    """The failed groups of each draw of the suite on the built producer."""
    for draw in range(count):
        cases = suite.cases(random.Random(7000 + draw), level)
        verdict = hostjudge.judge(NoBox(work), cases)
        yield {r.id.split("-")[0] for r in verdict.failed}


@pytest.mark.parametrize("design", [*RIGHT, SMOKE], ids=lambda p: p.stem)
def test_right_designs_and_the_smoke_pass_twenty_of_twenty(tmp_path, design):
    work = build(tmp_path, design)
    assert [bad for bad in draws(work, 1, DRAWS) if bad] == []


@pytest.mark.parametrize("name", WRONG)
def test_wrong_designs_fail_twenty_of_twenty_in_their_own_groups(tmp_path, name):
    work = build(tmp_path, PURE / f"{name}.c")
    assert list(draws(work, 1)) == [WRONG[name]] * DRAWS


@pytest.mark.parametrize("level", (1, 2))
def test_the_starter_fails(tmp_path, level):
    work = build(tmp_path, ROOT / "firmware/src/sg_pure.c")
    got = list(draws(work, level))
    assert got and all(got)
    assert all(bad <= set(suite.GROUPS) for bad in got)


def test_the_named_designs_are_present():
    assert {p.stem for p in PURE.glob("wrong_*.c")} == set(WRONG)
    assert {p.stem for p in RIGHT} == {
        "right_a_bitmap_ring16", "right_b_table_highest_queue64",
        "right_c_nibble_ring16_linked32", "right_d_parser_state", "right_e_parser_collect"}


def sample(*args):
    return subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh"), *args],
                          capture_output=True, text=True, check=False)


@pytest.mark.parametrize("design", [*RIGHT, SMOKE], ids=lambda p: p.stem)
def test_the_participants_sample_suite_accepts_every_right_design(design):
    ran = sample(str(design), "-Wextra", "-Werror")
    assert ran.returncode == 0 and "24 passed, 0 failed" in ran.stdout, ran.stdout + ran.stderr


def test_the_participants_sample_suite_fails_the_starter():
    ran = sample()
    assert ran.returncode == 1 and "FAIL" in ran.stdout, ran.stdout + ran.stderr


def test_the_sample_suite_has_at_most_24_known_answers():
    ran = sample(str(RIGHT[0]))
    lines = [x for x in ran.stdout.splitlines() if x.startswith(("ok ", "FAIL "))]
    assert len(lines) == 24
    text = (ROOT / "firmware/tests/test_pure.c").read_text()
    # a few known answers, not every length or every bit of the grader's suite
    assert len(__import__("re").findall(r"sg_check_datagram\(", text)) < 16
