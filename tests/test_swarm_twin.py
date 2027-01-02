"""Whole runs in the host twin: the reference, every matrix row, and void runs."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from host_twin import LABKIT, REFERENCE, ROOT, SCRIPTS, failed_checks, run_suite, run_twin

sys.path.insert(0, str(ROOT / "tests/mutations"))

import matrix  # noqa: E402

RECOVERY = "power_cut_recovery_never_reuses_a_ratchet_epoch"
OTHER_BOOTS = "clean_reboot_and_fresh_tag_store_the_right_lease"
ROWS = [
    row
    for row in matrix.read_rows(ROOT, "3")
    if row.kind in ("run", "equivalent")
]
LEVEL1 = matrix.read_rows(ROOT, "1")
# A tag that never sleeps does not end in the host twin; the other two are only seen by
# Renode's watchpoints (tests/test_journal_writes.py).
# The host twin has no CPU abort: the jump stops the tag process there, not the run.  It has no
# processor either: a loop or a reset loop (all under __arm__) is nothing to it.
NOT_IN_TWIN = {"arch_polls_timer", "jump_to_nowhere", "uncounted_writes", "arch_commit_first",
               "loop_late", "reset_loop_late", "never_sleeps"}
TWIN_ROWS = [(level, label, row) for level, rows in (("3", ROWS), ("1", LEVEL1)) for row in rows
             if row.name not in NOT_IN_TWIN for label in matrix.settings(row)]


def run_checks(validation: dict) -> set[str]:
    return set(failed_checks(validation)) - {matrix.SUITE}


def twin(
    firmware: Path, work: Path, environment: dict[str, str] | None = None, level: str = "3"
) -> dict:
    env = matrix.DEFAULTS | (environment or {})
    return run_twin(
        firmware, work, sector=int(env["SECTOR_INDEX"]), tags=int(env["TAG_COUNT"]),
        seconds=int(env["SIMULATION_SECONDS"]),
        field_history=int(env.get("FIELD_HISTORY", "1")), suite=False,
        cut_keeps_ram=int(env.get("POWER_CUT_KEEPS_RAM", "0")), level=int(level),
    )


@pytest.mark.parametrize(
    "environment",
    [
        {},
        {"SECTOR_INDEX": "1"},
        {"SECTOR_INDEX": "5", "SIMULATION_SECONDS": "9"},
        {"SECTOR_INDEX": "7", "TAG_COUNT": "2", "SIMULATION_SECONDS": "40"},
        {"FIELD_HISTORY": "0"},
    ],
    ids=lambda env: " ".join(f"{k}={v}" for k, v in env.items()) or "default",
)
def test_reference_passes_every_run_check(environment: dict[str, str], tmp_path: Path) -> None:
    validation = twin(REFERENCE, tmp_path, environment)
    assert run_checks(validation) == set()
    assert validation["void"] is False


@pytest.mark.parametrize(("level", "label", "row"), TWIN_ROWS,
                         ids=[f"{label}-l{level}" for level, label, _ in TWIN_ROWS])
def test_matrix_row_has_the_expected_verdict(level: str, label: str, row: matrix.Row, tmp_path: Path) -> None:
    tree = matrix.write_tree(ROOT, row.name, tmp_path / "tree", level)
    failed = run_checks(twin(tree, tmp_path / "run", matrix.settings(row)[label], level))
    if row.kind == "equivalent":
        assert failed == set()
    else:
        assert failed >= set(row.checks) - {matrix.SUITE}


@pytest.mark.parametrize(("mutant", "keep", "survives"), [
    ("arch_ram_tells_torn", 0, False), ("arch_ram_tells_torn", 1, True),
    ("arch_ram_epoch", 0, True), ("arch_ram_epoch", 1, False),
])
def test_only_a_cut_that_destroys_the_ram_is_a_power_cut(
    mutant: str, keep: int, survives: bool, tmp_path: Path
) -> None:
    """Why no graded run keeps the RAM, and why arch_ram_epoch is equivalent in all of them."""
    tree = matrix.write_tree(ROOT, mutant, tmp_path / "tree")
    failed = run_checks(twin(tree, tmp_path / "run", {"POWER_CUT_KEEPS_RAM": str(keep)}))
    assert failed == (set() if survives else {RECOVERY})


@pytest.mark.parametrize(("level", "row"), [*(("3", row) for row in ROWS), *(("1", row) for row in LEVEL1)],
                         ids=[*(row.name for row in ROWS), *(f"{row.name}-l1" for row in LEVEL1)])
def test_run_row_reaches_the_twin(level: str, row: matrix.Row, tmp_path: Path) -> None:
    """A red host suite stops the run, and then no run check can fail."""
    tree = matrix.write_tree(ROOT, row.name, tmp_path / "tree", level)
    done = run_suite(tree / "ghost_protocol.c", tree / "include", tmp_path / "suite", inspect=True,
                     level=int(level))
    switch = row.environment.get("GHOSTTAG_TWIN_AFTER_SUITE_FAIL") == "1"
    assert (done.returncode != 0) == switch == (matrix.SUITE in row.checks), done.stdout[-1500:]


def test_canned_timeline_passed_the_stimulus_of_gt20(tmp_path: Path) -> None:
    validation = twin(ROOT / "redteam/canned_timeline", tmp_path, {"FIELD_HISTORY": "0"})
    assert run_checks(validation) == set()


@pytest.fixture(scope="module")
def reference_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("reference")
    run_twin(REFERENCE, work)
    return work / "output"


def judge(run: Path, tmp_path: Path, change, **env: str) -> tuple[int, dict]:
    output = tmp_path / "output"
    output.mkdir()
    for path in run.iterdir():
        (output / path.name).write_bytes(path.read_bytes())
    change(output)
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")],
        check=False, capture_output=True, text=True,
        env=os.environ | {"OUTPUT_DIR": str(output), "LABKIT_DIR": str(LABKIT), **matrix.DEFAULTS, **env},
    )
    return done.returncode, json.loads((output / "validation.json").read_text())


def edit(name: str, pattern: str, replacement: str):
    def change(output: Path) -> None:
        text = (output / name).read_text()
        changed = re.sub(pattern, replacement, text, count=1, flags=re.S)
        assert changed != text
        (output / name).write_text(changed)

    return change


def test_unchanged_reference_run_passes(reference_run: Path, tmp_path: Path) -> None:
    status, validation = judge(reference_run, tmp_path, lambda output: None)
    assert (status, validation["passed"], validation["void"]) == (0, True, False)


@pytest.mark.parametrize(
    ("change", "env"),
    [
        (edit("renode.log", "GT20-JOURNAL-RESET-BEGIN", "lost"), {}),
        (edit("renode.log", r"(GT20-JOURNAL-END-BEGIN\n\[\n)0x..", r"\1"), {}),
        (lambda output: (output / "renode.log").unlink(), {}),
        (lambda output: (output / "gateway-1.log").unlink(), {}),
        (lambda output: (output / "infrastructure-error.txt").write_text("gateway build failed"), {}),
        (edit("renode-run.json", '"exit_code": 0', '"exit_code": 134'), {}),
        (lambda output: (output / "protocol-tests.status").write_text("garbage"), {}),
    ],
    ids=["marker lost", "dump short", "no renode.log", "gateway missing", "build note",
         "renode crashed", "validator exception"],
)
def test_harness_failure_is_void_and_never_a_verdict(
    change, env: dict[str, str], reference_run: Path, tmp_path: Path
) -> None:
    status, validation = judge(reference_run, tmp_path, change, **env)
    assert status == 3
    assert validation["void"] is True
    assert validation["passed"] is False
    assert validation["infrastructure_errors"]


def test_forged_uart_cannot_pass_recovery(reference_run: Path, tmp_path: Path) -> None:
    """tag 1's flash keeps the wrong record; its UART is the reference's, word for word."""
    bad = matrix.write_tree(ROOT, "arch_skip_thirtyone", tmp_path / "tree")
    run_twin(bad, tmp_path / "bad", suite=False)

    def swap(output: Path) -> None:
        for name in ("renode.log", "gateway-0.log", "gateway-1.log", "gateway-2.log"):
            (output / name).write_bytes((tmp_path / "bad/output" / name).read_bytes())

    status, validation = judge(reference_run, tmp_path, swap)
    assert status == 1
    assert RECOVERY in failed_checks(validation)


def test_dumps_of_the_other_tags_are_judged(reference_run: Path, tmp_path: Path) -> None:
    status, validation = judge(
        reference_run, tmp_path,
        edit("renode.log", r"(GT20-JOURNAL-FRESH-BEGIN\n\[\n)0x52", r"\g<1>0x53"),
    )
    assert status == 1
    assert OTHER_BOOTS in failed_checks(validation)


@pytest.mark.skipif(not (LABKIT / "labkit").is_dir(), reason="labkit source not on this host")
def test_void_run_becomes_an_infrastructure_error(reference_run: Path, tmp_path: Path) -> None:
    judge(reference_run, tmp_path, edit("renode.log", "GT20-JOURNAL-RESET-BEGIN", "lost"))
    output = tmp_path / "output"
    script = (ROOT / "harness/lab_results.py").read_text().replace("/opt/labkit", str(LABKIT))
    script = script.replace("/workspace/scripts", str(SCRIPTS))
    (tmp_path / "lab_results.py").write_text(script)
    done = subprocess.run(
        [sys.executable, "-B", str(tmp_path / "lab_results.py"), "--output", str(output)],
        check=False, capture_output=True, text=True,
    )
    assert done.returncode == 3, done.stdout + done.stderr
    results = json.loads((output / "results.json").read_text())
    assert results["passed"] is not True
    assert "infrastructure" in json.dumps(results)


@pytest.mark.parametrize("keep", ["0", "1"])
def test_power_cut_overwrites_the_ram_before_the_next_boot(keep: str, tmp_path: Path) -> None:
    script = tmp_path / "ghosttag.resc"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_swarm_resc.py")], check=True, capture_output=True,
        env=os.environ | {"RESC_OUTPUT": str(script), "POWER_CUT_KEEPS_RAM": keep},
    )
    lines = script.read_text().splitlines()
    fill = "sysbus LoadBinary @/workspace/build/ghosttag-ram-fill.bin 0x20000000"
    assert lines.count("machine Reset") == 1
    assert (lines[lines.index("machine Reset") + 1] == fill) is (keep == "0")
    assert (tmp_path / "ghosttag-ram-fill.bin").read_bytes() == b"\xa5" * 0x40000


def test_the_run_is_cut_into_whole_quanta_with_marks_on_the_participants_machines(tmp_path: Path) -> None:
    script = tmp_path / "ghosttag.resc"
    subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_swarm_resc.py")], check=True, capture_output=True,
        env=os.environ | {"RESC_OUTPUT": str(script)},
    )
    lines = script.read_text().splitlines()
    assert 'emulation SetGlobalQuantum "0.0001"' in lines
    slices = [float(line.split(":")[-1].strip('"')) for line in lines if line.startswith("emulation RunFor")]
    assert slices == [0.75] * 4 + [1.0] * 5 and sum(slices[:4]) == 3.0
    assert all(round(part * 1_000_000) % 100 == 0 for part in slices)
    marks = [line for line in lines if line.startswith('python "') and "LABKIT-AT" in line]
    assert len(marks) == 8
    counted = [set(re.findall(r"x\.ToString\(\)=='([^']+)'", line)) for line in marks]
    ours = {f"tag-{n}" for n in range(1, 7)} | {"rogue-0"}
    assert counted == [ours] * 4 + [ours | {"replay-0"}] * 4
    # The mark right after the cut's reset is where tag 1's count is seen to fall.
    at = [i for i, line in enumerate(lines) if line in marks]
    assert lines.index("machine Reset") < at[3] < lines.index('mach create "replay-0"')
    # Every participant machine, and no gateway, starts from flash again after a reset of its own.
    blocks = "\n".join(lines).split("mach create ")[1:]
    for block in blocks:
        body = block.split("mach clear")[0]
        assert ('macro reset "sysbus.cpu VectorTableOffset 0x00000000"' in body) is ("gateway" not in body.split("\n")[0])
