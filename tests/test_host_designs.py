"""The host suite on whole files, compiled with this machine's cc: correct designs pass every draw,
each wrong one fails. The grader runs the same driver and cases in a Sandbox."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"), str(KIT)]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

SMOKE = (ROOT / "trusted/smoke/smoke/mp_pure.c").read_text(encoding="ascii")
INIT = SMOKE[SMOKE.index("void mp_debounce_init"):SMOKE.index("bool mp_debounce_step")]


class NoBox:
    """hostjudge's sandbox without the sandbox: for a test, never for a verdict."""

    def __init__(self, work):
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        self.procs.append(subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env, **streams))
        return self.procs[-1]

    def kill(self, **_):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def failed(tmp_path, source, flags=(), seed=None):
    (tmp_path / "mp_pure.c").write_text(source, encoding="ascii")
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", "-Werror", *flags, f"-I{ROOT}/firmware/include", f"-I{KIT}/labkit/native",
                    "-o", str(tmp_path / "producer"), str(ROOT / "trusted/native/driver.c"), str(tmp_path / "mp_pure.c")],
                   check=True, capture_output=True, text=True)
    return {r.id for r in hostjudge.judge(NoBox(tmp_path), suite.cases(random.Random(seed))).failed}


OTHER_INIT = "void mp_debounce_init(struct mp_debounce *d)\n{\n\td->raw = 0xFF; /* nothing seen yet */\n\td->stable = 0;\n\td->since_us = 0;\n}\n\n"
EMPTY_INIT = "void mp_debounce_init(struct mp_debounce *d)\n{\n\t(void)d;\n}\n\n"


@pytest.mark.parametrize("init", [INIT, OTHER_INIT], ids=["smoke", "no-value-yet"])
def test_correct_designs_pass_every_draw(tmp_path, init):
    for seed in range(10):
        assert failed(tmp_path, SMOKE.replace(INIT, init), seed=seed) == set()


def test_an_init_that_does_nothing_is_caught(tmp_path):
    assert any(name.startswith("debounce-") for name in failed(tmp_path, SMOKE.replace(INIT, EMPTY_INIT)))


def test_the_starter_fails_every_function(tmp_path):
    names = failed(tmp_path, (ROOT / "firmware/src/mp_pure.c").read_text(encoding="ascii"), flags=("-Wno-error",))
    assert {name.split("-")[0] for name in names} == {"decode", "priority", "alarm", "debounce"}


PURE = sorted((ROOT / "tests" / "data" / "pure").glob("*.c"))
CORRECT = [p for p in PURE if not p.name.startswith("wrong_")]
WRONG = [p for p in PURE if p.name.startswith("wrong_")]


def judge_file(tmp_path, path, seed):
    return failed(tmp_path, path.read_text(encoding="ascii"), seed=seed)


@pytest.mark.parametrize("design", CORRECT, ids=lambda p: p.stem)
def test_complete_correct_designs_pass_twenty_of_twenty(tmp_path, design):
    passed = sum(judge_file(tmp_path, design, 7000 + draw) == set() for draw in range(20))
    assert passed == 20, (design.name, passed)


@pytest.mark.parametrize("design", WRONG, ids=lambda p: p.stem)
def test_wrong_designs_fail_twenty_of_twenty(tmp_path, design):
    caught = sum(bool(judge_file(tmp_path, design, 8000 + draw)) for draw in range(20))
    assert caught == 20, (design.name, caught)


def test_the_named_designs_are_present():
    names = {p.name for p in PURE}
    assert {
        "table16.c", "gray_diff.c", "deb_write_every.c", "deb_clear_time.c",
        "switch_thresholds.c", "priority_if4.c",
        "wrong_no_debounce.c", "wrong_decode_reversed.c", "wrong_threshold_gt.c",
    } <= names
