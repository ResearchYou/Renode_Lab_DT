from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from labkit import Results
from labkit.results import MAX_EVIDENCE, MAX_LINE, MAX_SERIES_POINTS, MAX_TIMELINE, build_errors


def make_results(**kwargs) -> Results:
    return Results("stm32-modbus-water-plant", "Water plant", **kwargs)


def test_check_prints_pass_and_fail_lines(capsys: pytest.CaptureFixture[str]) -> None:
    results = make_results()

    assert results.check("crc", "Frames carry a CRC", True, detail="120/120 frames") is True
    assert results.check("registers", "Registers follow the map", False) is False

    out = capsys.readouterr().out
    assert "[PASS] Frames carry a CRC: 120/120 frames" in out
    assert "[FAIL] Registers follow the map\n" in out


def test_duplicate_or_bad_check_id_raises() -> None:
    results = make_results()
    results.check("crc", "CRC", True)

    with pytest.raises(ValueError):
        results.check("crc", "CRC again", True)
    with pytest.raises(ValueError):
        results.check("Bad Id", "Uppercase", True)
    with pytest.raises(ValueError):
        results.check("crc2", "No weight", True, weight=0)


def test_unknown_group_or_level_raises() -> None:
    results = make_results()

    with pytest.raises(ValueError):
        results.check("crc", "CRC", True, group="nonsense")
    with pytest.raises(ValueError):
        results.metric("period", 1.0, group="nonsense")
    with pytest.raises(ValueError):
        results.event(0.0, "plc", "boot", level="debug")


def test_optional_failure_lowers_score_but_keeps_run_passing() -> None:
    results = make_results()
    results.check("crc", "CRC", True, weight=3)
    results.check("watchdog", "Watchdog", False, required=False)

    doc = results.to_dict()
    assert doc["passed"] is True
    assert doc["score"] == {"earned": 3, "possible": 4, "percent": 75.0}


def test_required_failure_fails_run_and_summary_says_so() -> None:
    results = make_results()
    results.check("crc", "CRC", True)
    results.check("registers", "Registers", False)

    doc = results.to_dict()
    assert doc["passed"] is False
    assert doc["summary"] == "1 of 2 points; 1 required check failed"


def test_build_failure_fails_run_and_keeps_first_error_lines(tmp_path: Path) -> None:
    log = tmp_path / "build.log"
    log.write_text(
        "".join(f"src/m{1 + i % 3}.c:{i}:5: error: boom {i}\n" for i in range(12))
        + "".join(f"src/w{i}.c:1:1: WARNING: careful {i}\n" for i in range(3)),
        encoding="utf-8",
    )
    results = make_results()
    results.build(False, seconds=1.5, log_path=log)
    results.check("crc", "CRC", True)

    doc = results.to_dict()
    assert doc["passed"] is False
    assert doc["build"]["warnings"] == 3
    assert len(doc["build"]["errors"]) == 10
    assert "error: boom 0" in doc["build"]["errors"][0]
    assert "error: boom 9" in doc["build"]["errors"][-1]
    assert doc["summary"].endswith("; build failed")

    results.build(False)
    assert results.to_dict()["build"]["ok"] is False


def test_series_is_downsampled_keeping_endpoints() -> None:
    results = make_results()
    points = [(float(i), float(i * i)) for i in range(5000)]

    results.series("level", "Tank level", points)

    kept = results.to_dict()["series"][0]["points"]
    assert len(kept) == MAX_SERIES_POINTS
    assert kept[0] == [0.0, 0.0]
    assert kept[-1] == [4999.0, float(4999**2)]
    assert all(b[0] > a[0] for a, b in zip(kept, kept[1:]))


def test_timeline_is_sorted_and_capped_with_marker() -> None:
    results = make_results()
    times = list(range(700))
    random.Random(7).shuffle(times)
    for t in times:
        results.event(float(t), "plc", f"note {t}")

    timeline = results.to_dict()["timeline"]
    assert len(timeline) == MAX_TIMELINE
    stamps = [e["t"] for e in timeline[:250] + timeline[251:]]
    assert stamps == sorted(stamps)
    marker = timeline[250]
    assert marker["source"] == "labkit"
    assert marker["level"] == "warn"
    assert marker["text"] == "201 events omitted"
    assert timeline[249]["t"] == 249.0
    assert timeline[250]["t"] == 250.0
    assert timeline[251]["t"] == 451.0


def test_log_tail_truncates_long_lines_and_marks_missing_file(tmp_path: Path) -> None:
    log = tmp_path / "uart.log"
    log.write_text("short\n" + "x" * (MAX_LINE + 50) + "\n", encoding="utf-8")

    results = make_results()
    results.log("UART", log)
    results.log("Trace", tmp_path / "nope.log")

    uart, trace = results.to_dict()["logs"]
    assert uart["path"] == "uart.log"
    assert uart["missing"] is False
    assert uart["tail"][0] == "short"
    assert len(uart["tail"][1]) == MAX_LINE
    assert trace == {"name": "Trace", "path": "nope.log", "missing": True, "tail": []}


def test_evidence_is_truncated() -> None:
    results = make_results()
    results.check("crc", "CRC", True, evidence=[f"line {i}" for i in range(MAX_EVIDENCE + 5)])

    evidence = results.to_dict()["checks"][0]["evidence"]
    assert len(evidence) == MAX_EVIDENCE


def test_write_creates_json_and_report_and_returns_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "output"
    results = make_results()
    results.check("crc", "CRC", True)
    results.check("registers", "Registers", False)

    assert results.write(out) == 1
    assert json.loads((out / "results.json").read_text())["schema"] == "labkit.results/1"
    assert "Water plant" in (out / "report.html").read_text()
    assert "LAB_RESULT scenario=stm32-modbus-water-plant variant=participant passed=0 " \
           "score=1/2 checks=1/2" in capsys.readouterr().out

    passing = make_results(variant="reference")
    passing.check("crc", "CRC", True)
    (out / "report.html").unlink()
    assert passing.write(out, report=False) == 0
    assert not (out / "report.html").exists()

def test_build_clips_long_error_and_tail_lines(tmp_path):
    log = tmp_path / "build.log"
    log.write_text("main.c:1: error: " + "x" * 1000 + "\n")
    r = Results("demo", "Demo")
    r.build(False, log_path=log)
    doc = r.to_dict()
    assert len(doc["build"]["errors"][0]) == 400
    assert len(doc["build"]["log_tail"][0]) == 400


def test_baseline_reports_progress_beyond_the_starter(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    results = Results("demo", "Demo")
    results.check("build", "Builds", True)
    results.check("boot", "Boots", True, weight=2)
    results.check("crc", "CRC", True, weight=3)
    results.check("timeout", "Timeout", False, weight=4)
    results.baseline(["build", "boot"])

    doc = results.to_dict()

    assert doc["score"] == {"earned": 6, "possible": 10, "percent": 60.0}
    assert doc["task"] == {
        "baseline_ids": ["build", "boot"], "unknown_baseline_ids": [], "checks_passed": 1,
        "checks_total": 2, "points_earned": 3, "points_possible": 7, "percent": 42.9, "regressions": [],
    }
    assert [c["in_starter"] for c in doc["checks"]] == [True, True, False, False]
    assert doc["summary"].endswith("task progress 1 of 2 checks beyond the starter")
    results.write(tmp_path)
    assert "checks=3/4 task=1/2" in capsys.readouterr().out


def test_baseline_names_regressions_and_unknown_ids(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    results = Results("demo", "Demo")
    results.check("boot", "Boots", False)
    results.check("crc", "CRC", True)
    results.baseline(["boot", "gone", "boot"])

    doc = results.to_dict()

    assert doc["task"]["regressions"] == ["boot"]
    assert doc["task"]["baseline_ids"] == ["boot"]
    assert doc["task"]["unknown_baseline_ids"] == ["gone"]
    assert "1 check the starter passed now fails" in doc["summary"]
    assert doc["passed"] is False
    results.write(tmp_path)
    assert "baseline names checks this run does not have: gone" in capsys.readouterr().out


def test_without_baseline_the_document_has_no_task_fields() -> None:
    results = Results("demo", "Demo")
    results.check("boot", "Boots", True)

    doc = results.to_dict()

    assert "task" not in doc
    assert "in_starter" not in doc["checks"][0]
    assert doc["summary"] == "1 of 1 points"


def test_baseline_rejects_a_bad_id() -> None:
    with pytest.raises(ValueError):
        Results("demo", "Demo").baseline(["Not An Id"])


def test_void_run_document_exit_code_and_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    results = make_results()
    results.run_info(run_id="rid-void-7")
    results.check("build", "Builds", True, weight=2)
    results.check("registers", "Registers", False, weight=1)
    results.check("thermal", "No module above 60 degC", None, weight=5, detail="not judged: replay differs")
    results.infrastructure_error("replay differs from the logged TRUTH: first differing tick=10",
                                 t=0.1, events=["n1 TRUTH tick=10", "n5 PHYS tick=9"])

    doc = results.to_dict()

    assert doc["void"] is True
    assert doc["verdict"] == "void"
    assert doc["passed"] is False
    assert doc["infrastructure_error"] == {
        "text": "replay differs from the logged TRUTH: first differing tick=10",
        "t": 0.1,
        "events": ["n1 TRUTH tick=10", "n5 PHYS tick=9"],
    }
    assert doc["score"] == {"earned": 2, "possible": 3, "percent": 66.7}
    assert doc["checks"][2]["passed"] is None
    assert "could not judge this run" in doc["summary"]
    assert "does not count" in doc["summary"]
    assert "replay differs from the logged TRUTH: first differing tick=10" in doc["summary"]
    assert "rid-void-7" in doc["summary"]

    out = tmp_path / "out"
    assert results.write(out) == 3
    saved = json.loads((out / "results.json").read_text())
    assert saved["void"] is True and saved["verdict"] == "void"
    stdout = capsys.readouterr().out
    assert "[NOT JUDGED] No module above 60 degC: not judged: replay differs" in stdout
    assert "passed=0" in stdout and "verdict=void" in stdout
    page = (out / "report.html").read_text()
    assert "The platform could not judge this run; it does not count." in page
    assert "replay differs from the logged TRUTH: first differing tick=10" in page
    assert "rid-void-7" in page
    assert "not judged" in page


def test_normal_run_has_a_pass_or_fail_verdict(tmp_path: Path) -> None:
    passing = make_results()
    passing.check("crc", "CRC", True)
    assert passing.to_dict()["verdict"] == "pass"
    assert passing.to_dict()["void"] is False
    assert "infrastructure_error" not in passing.to_dict()

    failing = make_results()
    failing.check("crc", "CRC", False)
    assert failing.to_dict()["verdict"] == "fail"
    assert failing.write(tmp_path) == 1


def test_not_judged_check_counts_neither_for_nor_against(capsys: pytest.CaptureFixture[str],
                                                          tmp_path: Path) -> None:
    results = Results("demo", "Demo")
    results.check("build", "Builds", True, weight=1)
    results.check("boot", "Boots", None, weight=2, detail="instrument failed")
    results.check("crc", "CRC", True, weight=3)
    results.check("timeout", "Timeout", False, weight=4)
    results.baseline(["build", "boot"])

    doc = results.to_dict()

    assert doc["score"] == {"earned": 4, "possible": 8, "percent": 50.0}
    assert doc["task"]["checks_passed"] == 1
    assert doc["task"]["checks_total"] == 2
    assert doc["task"]["points_earned"] == 3
    assert doc["task"]["points_possible"] == 7
    assert doc["task"]["regressions"] == []
    # A check nobody judged makes the run void, even without infrastructure_error().
    assert doc["void"] is True and doc["verdict"] == "void"
    assert "check boot was not judged: instrument failed" in doc["summary"]
    assert "[NOT JUDGED] Boots: instrument failed" in capsys.readouterr().out
    assert results.write(tmp_path) == 3
    assert "checks=2/3 task=1/2 verdict=void" in capsys.readouterr().out


def test_infrastructure_error_accepts_no_time_or_events() -> None:
    results = make_results()
    results.infrastructure_error("validator could not replay")
    infra = results.to_dict()["infrastructure_error"]
    assert infra == {"text": "validator could not replay", "t": None, "events": []}


def test_a_check_nobody_judged_voids_the_run_by_itself(tmp_path: Path, capsys) -> None:
    results = Results("demo", "Demo")
    results.check("a", "A", True)
    results.check("b", "B", None, detail="replay unavailable")
    assert results.void and not results.passed()
    assert results.write(tmp_path, report=False) == 3
    doc = json.loads((tmp_path / "results.json").read_text())
    assert doc["verdict"] == "void" and "check b was not judged" in doc["infrastructure_error"]["text"]


def test_new_check_and_window_fields_are_additive() -> None:
    plain = Results("demo", "Demo")
    plain.check("a", "A", False, detail="d")
    doc = plain.to_dict()
    assert set(doc["checks"][0]) == {"id", "title", "group", "passed", "weight", "required", "detail",
                                     "evidence", "hint"}
    assert "windows" not in doc and "previous" not in doc

    full = Results("demo", "Demo")
    full.check("a", "A", False, expected="1", actual="2", at=[3, float("nan")], see="Rules")
    full.window("late", 9.0, 9.5)
    full.window("early", 1, 2, checks=("a",), detail="why")
    doc = full.to_dict()
    assert {k: doc["checks"][0][k] for k in ("expected", "actual", "at", "see")} == {
        "expected": "1", "actual": "2", "at": [3.0], "see": "Rules"}
    assert doc["windows"][0] == {"label": "early", "start": 1.0, "end": 2.0, "checks": ["a"], "detail": "why"}
    assert doc["windows"][1]["label"] == "late"
    assert doc["schema"] == "labkit.results/1"


@pytest.mark.parametrize("start, end", [(2.0, 1.0), (0.0, float("inf"))])
def test_window_refuses_a_bad_interval(start: float, end: float) -> None:
    with pytest.raises(ValueError, match="start <= end"):
        Results("demo", "Demo").window("w", start, end)


CHECK_TABLE = [{"id": "host-suite", "title": "Host suite", "group": "build"},
               {"id": "stops", "title": "Stops in time", "group": "safety", "weight": 5},
               {"id": "extra", "title": "Extra", "required": False}]


def stopped(tmp_path, capsys, prepare, stage):
    results = Results("example", "Example")
    results.baseline(["stops"])
    prepare(results)
    code = results.stop_after(stage, CHECK_TABLE, tmp_path)
    return code, json.loads((tmp_path / "results.json").read_text()), capsys.readouterr().out


def test_a_red_build_ends_the_run_with_the_other_checks_not_run(tmp_path, capsys):
    code, doc, out = stopped(tmp_path, capsys, lambda r: r.build(False), "build")
    assert code == 1 and doc["verdict"] == "fail" and doc["void"] is False
    assert [(c["passed"], c["not_run"], c["detail"]) for c in doc["checks"]] == \
        [(None, True, "not run because the build failed")] * 3
    assert doc["score"] == {"earned": 0, "possible": 7, "percent": 0.0}
    assert doc["task"]["regressions"] == []
    assert "3 checks not run because the build failed" in doc["summary"] and "not judged" not in doc["summary"]
    assert "checks=0/3" in out and "verdict=fail" in out
    page = (tmp_path / "report.html").read_text()
    assert "not run because the build failed" in page and 'class="check fail"' not in page


def test_a_red_host_suite_ends_the_run_and_stopping_does_not_raise_the_score(tmp_path, capsys):
    def prepare(results):
        results.check("build", "Builds", True, group="build")
        results.check("host-suite", "Host suite", False, group="build", detail="3 of 4 cases right")

    code, doc, _ = stopped(tmp_path, capsys, prepare, "host suite")
    assert code == 1 and [c["passed"] for c in doc["checks"]] == [True, False, None, None]
    assert doc["checks"][1]["detail"] == "3 of 4 cases right" and "not_run" not in doc["checks"][1]
    assert doc["score"] == {"earned": 1, "possible": 8, "percent": 12.5}


def test_a_check_whose_situation_never_came_up_earns_nothing_and_voids_nothing(tmp_path, capsys):
    """RailLock, 1 January 2027: a run that ended at the first request had passed 20 of 30 points."""
    results = Results("example", "Example")
    results.baseline([])
    results.check("grants", "Routes are granted", False, weight=2, detail="no route was granted")
    results.not_shown("release", "Released behind the train", "in this run no train ran", group="safety", weight=3)
    results.check("boot", "Boots", True)
    assert results.write(tmp_path) == 1 and not results.void
    doc = json.loads((tmp_path / "results.json").read_text())
    release = doc["checks"][1]
    assert (release["passed"], release["not_run"], release["detail"]) == (None, True, "in this run no train ran")
    assert doc["score"] == {"earned": 1, "possible": 6, "percent": 16.7} and doc["void"] is False
    assert "1 required check failed; 1 check had nothing to judge" in doc["summary"]
    assert "[NOT SHOWN] Released behind the train: in this run no train ran" in capsys.readouterr().out


def test_a_check_with_nothing_to_judge_needs_a_failed_one_beside_it(tmp_path):
    results = Results("example", "Example")
    results.check("boot", "Boots", True)
    results.not_shown("release", "Released", "no train ran")
    with pytest.raises(ValueError, match="record it as failed"):
        results.write(tmp_path)
    results.check("grants", "Routes are granted", None, detail="the instrument failed")
    assert results.write(tmp_path) == 3
    with pytest.raises(ValueError, match="duplicate check id"):
        results.not_shown("release", "Released", "no train ran")


def test_a_run_cannot_be_stopped_at_a_green_stage(tmp_path):
    results = Results("example", "Example")
    results.check("host-suite", "Host suite", True)
    results.check("style", "Style", False, required=False)
    with pytest.raises(ValueError, match="did not fail"):
        results.stop_after("host suite", CHECK_TABLE, tmp_path)
    assert not (tmp_path / "results.json").exists()


def test_the_run_id_of_the_lab_goes_before_the_validators_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """The instructor looks a void run up by it, so the lab's id wins over a name in run_info."""
    monkeypatch.setenv("LAB_RUN_ID", "lab-7")
    results = make_results()
    results.run_info(run_id="own-1")
    assert results.to_dict()["run_id"] == "lab-7"
    assert Results("demo", "Demo", run_id="given-2").to_dict()["run_id"] == "given-2"


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "compiler"


def test_first_error_keeps_the_code_caret_and_note_lines(tmp_path: Path) -> None:
    r = Results("demo", "Demo")
    r.build(False, log_path=FIXTURES / "gcc_attrs.txt")
    build = r.to_dict()["build"]
    assert build["first_error"][0].endswith(
        "error: 'struct k_mem_partition' has no member named 'attrs'; did you mean 'attr'?")
    assert "   12 |         .attrs = K_MEM_PARTITION_P_RX_U_RX," in build["first_error"]
    assert "      |          ^~~~~" in build["first_error"]
    assert len(build["first_error"]) == 4  # stops before the next error: line
    assert "error: invalid operands" not in "\n".join(build["first_error"])

    r = Results("demo", "Demo")
    r.build(False, log_path=FIXTURES / "gcc_operands.txt")
    first = r.to_dict()["build"]["first_error"]
    assert first[0].endswith("error: invalid operands to binary | (have 'k_timeout_t' and 'long unsigned int')")
    assert first[1].strip().startswith("55 |") and "^" in first[2]
    assert len(first) == 3  # stops before the [25/185] ninja counter
    assert not any(line.startswith("[") for line in first)


def test_first_error_is_capped_at_twelve_lines(tmp_path: Path) -> None:
    r = Results("demo", "Demo")
    r.build(False, log_path=FIXTURES / "gcc_static_assert.txt")
    first = r.to_dict()["build"]["first_error"]
    assert len(first) == 12
    assert first[0].endswith("error: expression in static assertion is not constant")
    assert any("note: in definition of macro 'BUILD_ASSERT'" in line for line in first)
    assert any("note: in expansion of macro '_ARCH_MEM_PARTITION_ALIGN_CHECK'" in line for line in first)


def test_first_error_is_empty_for_a_passed_build_or_no_error(tmp_path: Path) -> None:
    r = Results("demo", "Demo")
    r.build(True, log_path=FIXTURES / "gcc_attrs.txt")
    assert r.to_dict()["build"]["first_error"] == []
    clean = tmp_path / "clean.log"
    clean.write_text("all good\n", encoding="utf-8")
    r.build(False, log_path=clean)
    assert r.to_dict()["build"]["first_error"] == []
    r.build(False)
    assert r.to_dict()["build"]["first_error"] == []
    assert r.to_dict()["build"]["errors"] == []


def test_first_error_falls_back_to_a_linker_error_with_its_neighbours(tmp_path: Path) -> None:
    log = tmp_path / "link.log"
    log.write_text(
        "[88/90] Linking C executable build/zephyr/zephyr.elf\n"
        "warn: earlier\n"
        "/usr/bin/ld: CMakeFiles/app.dir/src/main.c.obj: in function `main':\n"
        "src/main.c:12: undefined reference to `hub_read'\n"
        "collect2: ld returned 1 exit status\n"
        "too many lines\n",
        encoding="utf-8",
    )
    r = Results("demo", "Demo")
    r.build(False, log_path=log)
    first = r.to_dict()["build"]["first_error"]
    assert any("undefined reference to `hub_read'" in line for line in first)
    assert any("in function `main'" in line for line in first)
    assert len(first) <= 6 and all(line != "[88/90] Linking C executable build/zephyr/zephyr.elf" for line in first)
    assert r.to_dict()["build"]["errors"] == []


def test_first_error_lines_are_clipped_like_the_others(tmp_path: Path) -> None:
    log = tmp_path / "build.log"
    log.write_text("main.c:1: error: " + "x" * 1000 + "\n   1 | int x;\n", encoding="utf-8")
    r = Results("demo", "Demo")
    r.build(False, log_path=log)
    assert all(len(line) <= 400 for line in r.to_dict()["build"]["first_error"])


WEST = "ninja: build stopped: subcommand failed.\nFATAL ERROR: command exited with status 1: /usr/bin/cmake --build /run/labkit-a1/work/build\n"
LINKER = (
    "[150/185] Linking C executable zephyr/zephyr_pre0.elf\n"
    "FAILED: zephyr/zephyr_pre0.elf\n"
    ": && ccache arm-zephyr-eabi-gcc -o zephyr/zephyr_pre0.elf && :\n"
    "ld.bfd: app/libapp.a(main.c.obj): in function `main':\n"
    "/run/labkit-a1/work/app/src/main.c:12: undefined reference to `tm_start'\n"
    "collect2: error: ld returned 1 exit status\n") + WEST


def test_build_errors_names_each_error_once_without_the_sandbox():
    a = "/run/labkit-kb385pbj/work/app/src/tm24.c"
    log = (f"{a}: In function 'tm24_reset':\n"
           f"{a}:56:17: error: 'TM24_REG_RESET' undeclared (first use in this function)\n"
           f"{a}:56:17: note: each undeclared identifier is reported only once for each function it appears in\n"
           f"{a}:61:9: error: implicit declaration of function 'tm24_crc' [-Wimplicit-function-declaration]\n"
           f"{a}:61:9: error: implicit declaration of function 'tm24_crc' [-Wimplicit-function-declaration]\n") + WEST
    assert build_errors(log) == ("app/src/tm24.c:56:17: 'TM24_REG_RESET' undeclared; "
                                 "app/src/tm24.c:61:9: implicit declaration of function 'tm24_crc'")
    many = "".join(f"{a}:{n}:1: error: no {n}\n" for n in range(1, 10)) + WEST
    assert build_errors(many).endswith("app/src/tm24.c:5:1: no 5 (4 more)")
    assert build_errors(many, limit=1) == "app/src/tm24.c:1:1: no 1 (8 more)"
    missing = f"{a}:3:10: fatal error: tm.h: No such file or directory\ncompilation terminated.\n" + WEST
    assert build_errors(missing) == "app/src/tm24.c:3:10: tm.h: No such file or directory"


def test_a_linker_error_is_not_hidden_by_the_last_lines_of_gcc_and_west(tmp_path):
    assert build_errors(LINKER) == "app/src/main.c:12: undefined reference to `tm_start'"
    (tmp_path / "build.log").write_text(LINKER)
    r = Results("demo", "Demo")
    r.build(False, log_path=tmp_path / "build.log")
    build = r.to_dict()["build"]
    assert build["errors"] == []
    assert build["first_error"][1].endswith("undefined reference to `tm_start'")


def test_a_step_that_is_no_compiler_says_why_it_failed():
    log = FIXTURES / "kobject_threads.txt"  # PartiSafe, pt05-l1: the report said "exit code 1" and "FATAL ERROR"
    assert build_errors(log.read_text()) == "Too many thread objects (37); Increase CONFIG_MAX_THREAD_BYTES to 5"
    r = Results("demo", "Demo")
    r.build(False, log_path=log)
    assert r.to_dict()["build"]["first_error"] == ["Too many thread objects (37)", "Increase CONFIG_MAX_THREAD_BYTES to 5"]


def test_build_errors_is_empty_when_the_log_says_nothing():
    assert build_errors("") == build_errors(WEST) == build_errors("error-free\nall fine\n") == ""
