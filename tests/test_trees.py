"""The trees that are copied around: given files, sizes, patches, the platform file, the check lists."""

import re
import subprocess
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


def test_the_script_has_an_end_marker_and_one_gridclock_per_node(tmp_path):
    (tmp_path / "renode" / "platforms/cpus").mkdir(parents=True)
    (tmp_path / "renode" / gen_resc.STOCK).write_text(STOCK)
    work = tmp_path / "work"
    work.mkdir()
    plans = [checks.Plan(1, node, 1) for node in range(3)]
    text = gen_resc.write_run(plans, Path("/x/pmu.elf"), Path("/x/GridClock.cs"), tmp_path / "renode", work).read_text()
    assert text.count("Miscellaneous.GridClock @ sysbus 0x50000000") == 3 and "LABKIT-END" in text
    assert text.index("Logs") < text.index("Plan ")
    assert (work / "pmu2/plan.txt").read_text() == plans[1].text()


def test_evidence_files_are_the_logs_the_verdict_reads_and_nodes_run_one_after_the_other():
    yaml = (ROOT / "scenario.yaml").read_text()
    listed = re.search(r"^evidence_files:\n((?:  - .*\n)+)", yaml, re.M)[1].split("  - ")[1:]
    assert [line.strip() for line in listed] == ["pmu*/truth.csv", "pmu*/events.log"]
    grader = (ROOT / "trusted/tools/grade.py").read_text()
    assert all(f'"{line.strip().split("/")[1]}"' in grader for line in listed)
    assert "script.serial_execution()" in (ROOT / "trusted/tools/gen_resc.py").read_text()


def test_the_matrix_switch_is_recorded_under_the_name_the_gate_reads():
    assert "run_info(matrix_only=True)" in (ROOT / "trusted/tools/grade.py").read_text()
