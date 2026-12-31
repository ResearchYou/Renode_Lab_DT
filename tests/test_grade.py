"""The parts of grade.py that need no container: what is built, and when a run is void."""

import pytest

import grade
import gv_plan


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.setattr(grade, "WORK", tmp_path)
    plan = gv_plan.Plan(7)
    gv_plan.save(plan.capture, tmp_path / "capture.s16")
    gv_plan.save(gv_plan.array("h", bytes(2 * (plan.samples + 16))), tmp_path / "dac.s16")
    (tmp_path / "events.log").write_text("BOOT bursts=12000\nEND 12000\n")
    return tmp_path, plan


def test_a_whole_record_is_judged(work):
    dac, events = grade.evidence(work[1])
    assert len(dac) == work[1].samples + 16 and events[-1] == "END 12000"


@pytest.mark.parametrize("file,content", [("dac.s16", bytes(100)), ("events.log", b"BOOT bursts=12000\nEND 11999\n"), ("capture.s16", bytes(384000))])
def test_a_broken_record_voids_the_run(work, file, content):
    (work[0] / file).write_bytes(content)
    with pytest.raises(grade.PlatformError):
        grade.evidence(work[1])


def test_only_src_is_built_and_the_given_files_win(tmp_path, monkeypatch):
    mine = tmp_path / "firmware"
    (mine / "src").mkdir(parents=True)
    for name in ("Kconfig", "CMakeLists.txt", "prj.conf"):
        (mine / name).write_text("mine")
    (mine / "src/main.c").symlink_to("/etc/passwd")
    (mine / "src/extra.c").write_text("int extra;")
    monkeypatch.setattr(grade, "FIRMWARE", mine)
    app = grade.assemble(tmp_path)
    given = grade.HARNESS / "given"
    assert not (app / "Kconfig").exists() and (app / "src/extra.c").is_file()
    for name in ("CMakeLists.txt", "prj.conf", "src/main.c", "include/gara_audio.h"):
        assert not (app / name).is_symlink() and (app / name).read_bytes() == (given / name).read_bytes()


def test_the_budget_is_three_times_the_dearest_design_and_below_the_wall_limit():
    # dearest accepted design on labkit 1.9.0: poll_yield at level 2, 90.104 s (gv07-meas-l2)
    assert grade.CPU_BUDGET_S == 280.0 and grade.WALL_LIMIT_S == 500.0
    assert 3 * 90.104 <= grade.CPU_BUDGET_S < 3 * 90.104 + 10
    assert grade.WALL_LIMIT_S > grade.CPU_BUDGET_S
