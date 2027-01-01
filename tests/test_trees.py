"""The trees that are copied around: given files, sizes, patches, the platform file, the check lists."""

import re
import subprocess
import sys
from pathlib import Path

import checks
import gen_resc
import pytest
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
TREES = {"firmware": 1, "reference/firmware-l1": 1, "levels/2/firmware": 2, "reference/firmware-l2": 2}


@pytest.mark.parametrize("tree,level", TREES.items())
def test_given_files_are_the_graders(tree, level):
    for part in ("common", f"l{level}"):
        base = ROOT / "trusted/given" / part
        for path in base.rglob("*.[ch]"):
            assert (ROOT / tree / path.relative_to(base)).read_bytes() == path.read_bytes(), "run tests/sync_given.sh"


def test_level_2_starts_from_the_solution_of_level_1():
    for name in ("ptp_msg.c", "exchange.c"):
        assert (ROOT / "levels/2/firmware/src" / name).read_bytes() == (ROOT / "reference/firmware-l1/src" / name).read_bytes()
    for name in ("servo.c", "quality.c"):
        solved = (ROOT / "reference/firmware-l1/src" / name).read_text().replace('"gridsync.h"', '"sources.h"')
        assert (ROOT / "levels/2/firmware/src" / name).read_text().startswith(solved)


def test_every_patch_applies_and_has_a_row(tmp_path):
    text = (ROOT / "tests/mutations/EXPECTED").read_text()
    for level in (1, 2):
        rows = set(parse_expected(text, str(level)).mutants)
        names = {p.stem for p in (ROOT / f"tests/mutations/l{level}").glob("*.patch")}
        if level == 1:
            names |= {p.stem for p in (ROOT / "redteam/attacks").glob("*.patch")} | {"claims", "true_time", "loop_counter"}
        # reference_hold is an environment setting; reference_asym is the two-line change of tests/test_host_suite.py.
        held = {"reference_hold"} | ({"reference_asym"} if level == 1 else set())
        assert rows == names | {p.name for p in (ROOT / "accepted").glob(f"*_l{level}")} | held
        for patch in sorted((ROOT / f"tests/mutations/l{level}").glob("*.patch")):
            subprocess.run(["patch", "--dry-run", "-s", "-F0", "-p1", "-d", str(ROOT / f"reference/firmware-l{level}"), "-i", str(patch)],
                           check=True)
    for patch in (ROOT / "redteam/attacks").glob("*.patch"):
        subprocess.run(["patch", "--dry-run", "-s", "-F0", "-p1", "-d", str(ROOT / "firmware"), "-i", str(patch)], check=True)


def test_scenario_yaml_and_statements_name_the_same_checks():
    yaml = (ROOT / "scenario.yaml").read_text()
    listed = re.search(r"^checks:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
    assert [line.strip() for line in listed] == [i for i in checks.TABLE]
    baseline = re.search(r"^baseline:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
    assert tuple(line.strip() for line in baseline) == checks.BASELINE
    for level, path in ((1, "ide/problem/problem.md"), (2, "levels/2/problem/problem.md")):
        table = re.findall(r"^\| `([a-z-]+)` \|", (ROOT / path).read_text(), re.M)
        assert set(table) == {row["id"] for row in checks.table(level)}


STOCK = "\n".join([f"timer{i}: Timers.STM32_Timer @ sysbus <0x40000000, +0x400>".replace("<0x40000000, +0x400>", "0x40000000")
                   for i in range(1, 15)] + ["rtc: Timers.STM32F4_RTC @ sysbus 0x40002800", "iwdg: Timers.STM32_IndependentWatchdog @ sysbus 0x40003000",
                                             "usart2: UART.STM32_UART @ sysbus 0x40004400"]) + "\n"


def test_the_platform_file_has_no_timekeeper():
    text = gen_resc.platform(STOCK)
    assert text.count("@ none") == 16 and "usart2: UART.STM32_UART @ sysbus 0x40004400" in text
    with pytest.raises(RuntimeError):
        gen_resc.platform(STOCK.replace("rtc:", "clock:"))


def _script(tmp_path, level=1):
    (tmp_path / "renode" / "platforms/cpus").mkdir(parents=True)
    (tmp_path / "renode" / gen_resc.STOCK).write_text(STOCK)
    work = tmp_path / "work"
    work.mkdir()
    plans = [checks.Plan(1, node, level) for node in range(3)]
    return gen_resc.write_run(plans, Path("/x/pmu.elf"), Path("/x/GridClock.cs"), tmp_path / "renode", work).read_text(), work, plans


def test_the_script_has_an_end_marker_and_one_gridclock_per_node(tmp_path):
    text, work, plans = _script(tmp_path)
    assert text.count("Miscellaneous.GridClock @ sysbus 0x50000000") == 3 and "LABKIT-END" in text
    assert "LABKIT_END_FILE" in text and "echo \"LABKIT-END " in text
    assert text.index("Logs") < text.index("Plan ")
    assert (work / "pmu2/plan.txt").read_text() == plans[1].text()


@pytest.mark.parametrize("level,seconds", [(1, 40.02), (2, 85.02)])
def test_the_run_is_ten_quanta_aligned_slices_that_count_every_node(tmp_path, level, seconds):
    text, _, _ = _script(tmp_path, level)
    rows = text.splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [i for i, row in enumerate(rows) if "LABKIT-AT " in row]
    assert len(runs) == gen_resc.MARKS == 10 and len(marks) == 9
    assert all(m == i + 1 for i, m in zip(runs, marks))
    slices = [row.split('"')[1] for row in rows if row.startswith("emulation RunFor")]
    micros = [round(sum(float(x) * m for x, m in zip(part.split(":")[1:], (60, 1))) * 1_000_000)
              for part in slices]
    assert sum(micros) == round(seconds * 1_000_000)
    assert all(part % round(gen_resc.QUANTUM_S * 1_000_000) == 0 for part in micros)
    marks_text = [rows[i] for i in marks]
    assert all(" busy=" in mark for mark in marks_text)
    assert all(all(f"=='{name}'" in mark for mark in marks_text) for name in gen_resc.BUSY_MACHINES)
    assert "LABKIT-END" in rows[runs[-1] + 1]
    assert rows[runs[-1] + 2].startswith('echo "LABKIT-END ') and rows[runs[-1] + 3] == "quit"


def test_the_script_unregisters_the_memory_the_board_does_not_have(tmp_path):
    text, _, _ = _script(tmp_path)
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert text.count(f"sysbus Unregister sysbus.{name}") == 3
    assert text.index("Unregister sysbus.rom2") < text.index("sysbus LoadELF")
    assert text.index("Unregister sysbus.fsmcBank1") < text.index("Miscellaneous.GridClock")


def test_evidence_files_are_the_logs_the_verdict_reads_and_nodes_run_one_after_the_other():
    yaml = (ROOT / "scenario.yaml").read_text()
    listed = re.search(r"^evidence_files:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
    assert [line.strip() for line in listed] == ["pmu*/truth.csv", "pmu*/events.log"]
    grader = (ROOT / "trusted/tools/grade.py").read_text()
    assert all(f'"{line.strip().split("/")[1]}"' in grader for line in listed)
    assert "script.serial_execution()" in (ROOT / "trusted/tools/gen_resc.py").read_text()


def test_the_matrix_switch_is_recorded_under_the_name_the_gate_reads():
    assert "run_info(matrix_only=True)" in (ROOT / "trusted/tools/grade.py").read_text()


def test_the_new_mutants_have_their_rows_and_the_twin_does_not_predict_them():
    sys.path.insert(0, str(ROOT / "tests/mutations"))
    import predict
    from labkit.matrix import parse_expected

    text = (ROOT / "tests/mutations/EXPECTED").read_text()
    level1 = parse_expected(text, "1").mutants
    level2 = parse_expected(text, "2").mutants
    for rows, spin in ((level1, "busy_poll"), (level2, "spin")):
        assert rows[spin].always == {"run-completes"} and not rows[spin].sometimes
        assert rows["poll_yield"].always == {"run-completes"} and not rows["poll_yield"].sometimes
        assert rows["jump_to_nowhere"].always == {"run-completes"} and not rows["jump_to_nowhere"].sometimes
        assert rows["poll_sleep"].declared == "solution"
        for late in ("loop_late", "reset_loop_late"):
            assert rows[late].always == {"run-completes"} and not rows[late].sometimes
    assert {"busy_poll", "spin", "poll_yield", "jump_to_nowhere", "poll_sleep",
            "loop_late", "reset_loop_late"} <= predict.NOT_PREDICTABLE
    assert "while (k_uptime_get() < 1000000)" in (ROOT / "tests/mutations/l1/busy_poll.patch").read_text()
    assert "k_yield();" in (ROOT / "tests/mutations/l1/poll_yield.patch").read_text()
    assert "k_yield();" in (ROOT / "tests/mutations/l2/poll_yield.patch").read_text()
    assert "0x60000001u" in (ROOT / "tests/mutations/l1/jump_to_nowhere.patch").read_text()
    assert "k_usleep(100);" in (ROOT / "tests/mutations/l1/poll_sleep.patch").read_text()


@pytest.mark.parametrize("level, plan_s, at_ms", [(1, 40.02, 13300), (2, 85.02, 30000)])
def test_the_late_loops_begin_inside_a_slice_after_a_quarter_of_the_run(level, plan_s, at_ms):
    for name in ("loop_late", "reset_loop_late"):
        patch = (ROOT / f"tests/mutations/l{level}/{name}.patch").read_text()
        assert f">= {at_ms}" in patch, name
    slices = at_ms / 1000 / (plan_s / gen_resc.MARKS)
    assert slices > 2.5 and 0.2 < slices % 1 < 0.8


def test_every_node_starts_from_flash_again_after_a_reset(tmp_path):
    text, _, plans = _script(tmp_path)
    for plan in plans:
        block = text.split(f'mach create "pmu{plan.node + 1}"')[1].split("mach clear")[0]
        line = f'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency {plan.nvic_hz}"'
        assert block.count(line) == 1 and block.index("LoadELF") < block.index(line)
