"""The MedPanel references and starters (R1..R4): tree shape, clean reference sources,
level 2 starter = level 1 reference plus TODO(level 2), typed-line counts, host suites."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model"),
                str(ROOT / "trusted/native"), str(KIT)]

import suite  # noqa: E402
import typed_lines  # noqa: E402
from labkit import hostjudge  # noqa: E402

SOURCES = ("mp_pure.c", "medpanel.c")
REF1 = ROOT / "reference" / "firmware-l1" / "src"
REF2 = ROOT / "reference" / "firmware-l2" / "src"
START1 = ROOT / "firmware" / "src"
START2 = ROOT / "levels" / "2" / "firmware" / "src"
SMOKE_SWITCHES = ("raw_irq", "raw_poll", "edge_a_rising", "key_edge_nodeb", "key_poll_nodeb",
                  "no_hysteresis", "decode_half", "decode_reversed", "silence_ignored",
                  "ack_ignored", "threshold_at_clear", "no_min_duration", "no_latch",
                  "buzzer_steady", "poll_120ms", "priority_lowest", "WRONG_DEBOUNCE_NONE",
                  "WRONG_DECODE_REVERSED", "WRONG_THRESHOLD_GT", "probe_log_inject", "MP_LEVEL")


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


def test_reference_tree_shape():
    for src in (REF1, REF2, START2):
        for name in SOURCES:
            assert (src / name).is_file(), src / name
    assert (ROOT / "levels" / "1" / "LEVEL").read_text(encoding="ascii").strip() == "1"
    assert (ROOT / "levels" / "2" / "LEVEL").read_text(encoding="ascii").strip() == "2"
    assert (START1 / "mp_pure.c").is_file() and (START1 / "medpanel.c").is_file()
    stage = (ROOT / "trusted" / "tools" / "stage.sh").read_text(encoding="ascii")
    assert '"$ROOT/reference" "$ROOT/levels"' in stage


def test_reference_has_no_ifdef_and_no_smoke_switch():
    for directory in (ROOT / "reference", ROOT / "levels"):
        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="ascii")
            assert "#if" not in text, path
            for name in SMOKE_SWITCHES:
                assert name not in text, (path, name)


def test_level2_starter_is_level1_reference_apart_from_todo_lines():
    todos = []
    for name in SOURCES:
        ref = (REF1 / name).read_text(encoding="ascii").splitlines()
        starter = (START2 / name).read_text(encoding="ascii").splitlines()
        stripped = [line for line in starter if "TODO(level 2)" not in line]
        assert stripped == ref, name
        todos.extend(line for line in starter if "TODO(level 2)" in line)
    assert todos
    assert any("TODO(level 2)" in line for line in
               (START2 / "medpanel.c").read_text(encoding="ascii").splitlines())


def test_typed_lines_printed_and_under_cap(capsys):
    for level, starter, reference in ((1, START1, REF1), (2, START2, REF2)):
        per, total = typed_lines.counts(starter, reference)
        print(f"level {level}: {per} total {total}")
        assert per["medpanel.c"] > 0
        assert total <= 250, (level, total)
    captured = capsys.readouterr().out
    assert "level 1:" in captured and "level 2:" in captured


@pytest.mark.parametrize("reference", [REF1, REF2], ids=["l1", "l2"])
def test_reference_pure_passes_sample_suite(reference):
    result = subprocess.run(["bash", str(ROOT / "firmware" / "tests" / "run.sh"),
                             str(reference / "mp_pure.c")],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "21 cases, 21 passed, 0 failed" in result.stdout


@pytest.mark.parametrize("reference", [REF1, REF2], ids=["l1", "l2"])
def test_reference_pure_passes_five_returned_value_draws(tmp_path, reference):
    work = tmp_path / reference.parents[1].name
    work.mkdir()
    (work / "mp_pure.c").write_text((reference / "mp_pure.c").read_text(encoding="ascii"),
                                    encoding="ascii")
    build = subprocess.run(
        ["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
         f"-I{ROOT / 'firmware' / 'include'}", f"-I{KIT / 'labkit' / 'native'}",
         "-o", str(work / "producer"), str(ROOT / "trusted" / "native" / "driver.c"),
         str(work / "mp_pure.c")],
        capture_output=True, text=True, check=False)
    assert build.returncode == 0, build.stdout + build.stderr
    for draw in range(5):
        verdict = hostjudge.judge(NoBox(work), suite.cases(random.SystemRandom()))
        assert verdict.ok, (draw, [f"{r.id}: {r.detail}" for r in verdict.failed[:5]])