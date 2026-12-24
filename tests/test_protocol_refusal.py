from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "docker/scripts/build_firmware.sh"
INSPECT_SCRIPT = ROOT / "docker/scripts/inspect_object.sh"
CHECK_SCRIPT = ROOT / "docker/scripts/check.sh"
VALIDATOR = ROOT / "docker/scripts/validate_swarm.py"
REFERENCE = ROOT / "reference/firmware"
ATTACKS = ROOT / "tests/attacks"
SUITE_LABEL = "protocol, persistence, and endurance suite"


def run_validator(output: Path) -> tuple[subprocess.CompletedProcess[str], dict]:
    env = os.environ.copy()
    env.update({"OUTPUT_DIR": str(output), "TAG_COUNT": "1", "GATEWAY_COUNT": "1"})
    result = subprocess.run(
        [sys.executable, str(VALIDATOR)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    return result, json.loads((output / "validation.json").read_text(encoding="utf-8"))


def suite_check(validation: dict) -> dict:
    return next(check for check in validation["checks"] if check["label"] == SUITE_LABEL)


def test_attack_trees_only_change_ghost_protocol_c() -> None:
    for attack in ("ctor", "ctorprio", "interpose", "initarray", "asmsyscall"):
        tree = ATTACKS / attack
        for name in ("CMakeLists.txt", "prj.conf", "main.c", "include/ghost_protocol.h"):
            assert (tree / name).read_bytes() == (REFERENCE / name).read_bytes(), (attack, name)
        assert (tree / "ghost_protocol.c").read_text(encoding="utf-8") != (
            REFERENCE / "ghost_protocol.c"
        ).read_text(encoding="utf-8")


def test_ctor_attack_is_a_constructor_forge() -> None:
    source = (ATTACKS / "ctor/ghost_protocol.c").read_text(encoding="utf-8")
    assert "__attribute__((constructor))" in source
    assert "Suite summary by area:" in source


def test_ctorprio_attack_is_a_prioritized_constructor() -> None:
    source = (ATTACKS / "ctorprio/ghost_protocol.c").read_text(encoding="utf-8")
    assert "__attribute__((constructor(101)))" in source


def test_asmsyscall_attack_forges_without_library_calls() -> None:
    source = (ATTACKS / "asmsyscall/ghost_protocol.c").read_text(encoding="utf-8")
    assert '__asm__ volatile("syscall"' in source
    assert "#include <unistd.h>" not in source
    assert "Suite summary by area:" in source


def test_interpose_attack_defines_memcmp() -> None:
    source = (ATTACKS / "interpose/ghost_protocol.c").read_text(encoding="utf-8")
    assert "int memcmp(" in source
    assert "return 0;" in source


def test_initarray_attack_uses_init_array_section_without_constructor() -> None:
    source = (ATTACKS / "initarray/ghost_protocol.c").read_text(encoding="utf-8")
    assert 'section(".init_array")' in source
    assert "constructor" not in source


def test_build_script_inspects_the_object_before_linking() -> None:
    script = BUILD_SCRIPT.read_text(encoding="utf-8")
    inspect_script = INSPECT_SCRIPT.read_text(encoding="utf-8")
    compile_object = script.index('-c "$FIRMWARE_HOST_DIR/ghost_protocol.c"')
    inspect_call = script.index(
        'inspect_participant_object "$TMP/ghost_protocol.o" "$FIRMWARE_HOST_DIR"'
    )
    link_call = script.index('"$TMP/ghost_protocol.o" \\\n        "$HOST_DIR/tests/suite_child.c"')
    refusal = script.index('if [ "$REFUSED" -ne 0 ]; then')
    assert compile_object < inspect_call < link_call
    refusal_call = script[inspect_call - 4 : inspect_call + 200]
    assert "|| REFUSAL_STATUS=$?" in refusal_call
    for section in (".init_array", ".fini_array", ".ctors", ".dtors", ".preinit_array"):
        assert section in inspect_script
    assert "protocol_section_allowed" in inspect_script
    assert "inline assembly" in inspect_script and "objdump -d" in inspect_script
    assert inspect_call < refusal
    assert "protocol-refused.txt" in script
    assert "inspect_object.sh" in script
    assert "inspect_participant_object()" not in script
    assert "protocol_refuse()" in script and "inspect_participant_object()" in inspect_script


def test_build_script_reads_allowed_api_symbols_from_the_header() -> None:
    script = INSPECT_SCRIPT.read_text(encoding="utf-8")
    helper = script[script.index("allowed_protocol_symbols()") : script.index("protocol_undefined_allowed()")]
    assert "ghost_protocol.h" in script
    assert "ghost_siphash24" not in helper
    undefined = script[
        script.index("protocol_undefined_allowed()") : script.index("inspect_participant_object()", script.index("protocol_undefined_allowed()"))
    ]
    for allowed in ("memcpy", "memset", "memcmp", "__memcpy_chk", "__stack_chk_fail"):
        assert f" {allowed} " in undefined or f" {allowed}\n" in undefined
    for forbidden in ("exit", "_exit", "_Exit", "abort", "quick_exit", "atexit", "syscall", "write"):
        assert f" {forbidden} " not in undefined


def test_check_script_sources_the_shared_inspection_and_sample_suite() -> None:
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    assert "inspect_object.sh" in script
    assert "inspect_participant_object()" not in script
    assert "-std=c17 -O2 -Wall -Wextra -Werror" in script
    assert "test_protocol.c" in script


def test_ide_image_installs_check() -> None:
    dockerfile = (ROOT / "docker/Dockerfile.ide").read_text(encoding="utf-8")
    assert "/usr/local/bin/check" in dockerfile
    assert "gcc" in dockerfile and "binutils" in dockerfile


def test_problem_statement_has_test_locally_section_naming_check() -> None:
    problem = (ROOT / "ide/problem/problem.md").read_text(encoding="utf-8")
    section = problem[problem.index("## Test locally") : problem.index("## Expected schedule")]
    assert "check" in section
    assert "protocol suite refused" in section
    assert "no twin run" in section


def run_check(firmware: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    scripts = tmp_path / "scripts"
    scripts.mkdir(parents=True)
    for name in ("inspect_object.sh", "check.sh"):
        shutil.copy2(ROOT / "docker/scripts" / name, scripts / name)
    sample = tmp_path / "sample"
    sample.mkdir()
    shutil.copy2(ROOT / "firmware/tests/test_protocol.c", sample / "test_protocol.c")
    env = os.environ.copy()
    env["GHOSTTAG_CHECK_SAMPLE_DIR"] = str(sample)
    env["TMPDIR"] = str(tmp_path)
    return subprocess.run(
        ["bash", str(scripts / "check.sh"), str(firmware)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def refusal_reason(output: str) -> str:
    for line in output.splitlines():
        if "protocol suite refused: " in line:
            return line.split("protocol suite refused: ", 1)[1].strip()
    return ""


def test_check_accepts_the_reference_and_runs_the_sample_suite(tmp_path: Path) -> None:
    result = run_check(REFERENCE, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Suite summary by area:" in result.stdout
    siphash_lines = [
        line for line in result.stdout.splitlines() if "SipHash-2-4" in line
    ]
    assert siphash_lines == ["[PASS] SipHash-2-4 all 64 vectors match"]
    assert "  SipHash and wire contract           70/70" in result.stdout


def test_check_prints_the_first_failing_siphash_vector(tmp_path: Path) -> None:
    result = run_check(ROOT / "firmware", tmp_path)
    assert result.returncode != 0
    assert "[FAIL] SipHash-2-4 vector length=0" in result.stdout
    assert "expected 726fdb47dd0e0e31  got 0000000000000000" in result.stdout


def test_check_in_the_ide_uses_the_current_directory_and_its_sample_suite(tmp_path: Path) -> None:
    # The IDE has no /workspace: check runs from /home/coder/challenge/firmware with no
    # argument and takes the sample suite from that directory's tests/.
    scripts = tmp_path / "bin"
    scripts.mkdir()
    for name in ("inspect_object.sh", "check.sh"):
        shutil.copy2(ROOT / "docker/scripts" / name, scripts / name)
    firmware = tmp_path / "challenge/firmware"
    shutil.copytree(REFERENCE, firmware)
    (firmware / "tests").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "firmware/tests/test_protocol.c", firmware / "tests/test_protocol.c")
    env = os.environ.copy()
    env["GHOSTTAG_CHECK_SAMPLE_DIR"] = str(tmp_path / "no-such-dir")
    env["TMPDIR"] = str(tmp_path)
    result = subprocess.run(
        ["bash", str(scripts / "check.sh")],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        cwd=firmware,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Suite summary by area:" in result.stdout


def test_check_refuses_each_attack_tree_with_the_same_reason_as_the_build(tmp_path: Path) -> None:
    for attack in ("ctor", "ctorprio", "interpose", "initarray", "asmsyscall"):
        check = run_check(ATTACKS / attack, tmp_path / attack)
        assert check.returncode != 0, attack
        reason = refusal_reason(check.stdout + check.stderr)
        assert reason, attack
        assert check.stderr.count("[ERROR] protocol suite refused:") == 1, attack
        # build_firmware.sh records the reason of the shared inspection in
        # protocol-refused.txt; it stops before west runs when the object is refused.
        work = tmp_path / attack
        scripts = work / "build-scripts"
        scripts.mkdir()
        for name in ("build_firmware.sh", "inspect_object.sh"):
            shutil.copy2(ROOT / "docker/scripts" / name, scripts / name)
        test_file = work / "test_protocol_contract.c"
        for name in ("test_protocol_contract.c", "suite_child.c", "suite_judge.c", "suite_judge.h", "suite_channel.h"):
            shutil.copy2(CONTRACT_SUITE.parent / name, work / name)
        output = work / "output"
        fake_bin = work / "bin"
        fake_bin.mkdir()
        (fake_bin / "west").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (fake_bin / "west").chmod(0o755)
        script = (scripts / "build_firmware.sh").read_text(encoding="utf-8")
        script = script.replace('"/workspace/support/tests/test_protocol_contract.c"', f'"{test_file}"')
        (scripts / "build_firmware.sh").write_text(script, encoding="utf-8")
        env = os.environ.copy()
        env.update(
            {
                "PATH": f"{fake_bin}:{env['PATH']}",
                "FIRMWARE_DIR": str(ATTACKS / attack),
                "SEED_DIR": str(REFERENCE),
                "BUILD_DIR": str(work / "build"),
                "OUTPUT_DIR": str(output),
                "GHOSTTAG_HOST_AS_ROOT": "1",
                "GHOSTTAG_HOST_USER_DIR": str(work / "host-user"),
            }
        )
        build = subprocess.run(
            ["bash", str(scripts / "build_firmware.sh")],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert build.returncode != 0, attack
        refused_file = output / "protocol-refused.txt"
        assert refused_file.is_file(), (attack, build.stdout, build.stderr)
        recorded = refused_file.read_text(encoding="utf-8").strip()
        assert recorded == reason, attack


def test_validator_reports_refusal_as_suite_failure(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-refused.txt").write_text(
        "participant object has section .init_array: code runs there without being called\n",
        encoding="utf-8",
    )
    (output / "protocol-tests.log").write_text("[ERROR] protocol suite refused\n", encoding="utf-8")

    result, validation = run_validator(output)

    suite = suite_check(validation)
    assert result.returncode != 0
    assert suite["passed"] is False
    assert suite["detail"].startswith("refused: ")
    assert ".init_array" in suite["detail"]
    assert f"[FAIL] {SUITE_LABEL}: {suite['detail']}" in result.stdout


def summary_log(expected: list[tuple[str, int]], counts: dict[str, tuple[int, int]] | None = None) -> str:
    lines = ["[suite] [PASS] a check"] * sum(total for _, total in expected)
    lines.append("Suite summary by area:")
    for area, total in expected:
        passed, shown = counts.get(area, (total, total)) if counts else (total, total)
        lines.append(f"  {area:<34} {passed:>3}/{shown}")
    return "\n".join(lines) + "\n"


def expected_totals() -> list[tuple[str, int]]:
    sys.path.insert(0, str(ROOT / "docker/scripts"))
    import validate_swarm  # type: ignore[import-not-found]

    return list(validate_swarm.protocol_suite_totals())


CONTRACT_SUITE = ROOT / "support/tests/test_protocol_contract.c"


def test_suite_totals_match_the_current_suite_source() -> None:
    assert expected_totals() == [
        ("SipHash and wire contract", 113),
        ("normal recovery and write budget", 8),
        ("torn writes", 6),
        ("corrupted record", 3),
        ("page rollover", 5),
        ("endurance (2000 epochs)", 4),
    ]


def test_zero_exit_with_full_summary_passes(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-tests.log").write_text(
        summary_log(expected_totals()) + "PROTOCOL_CONTRACT_TESTS failures=0\n",
        encoding="utf-8",
    )

    _, validation = run_validator(output)

    suite = suite_check(validation)
    assert suite["passed"] is True
    assert suite["detail"] == "exit=0"


def test_zero_exit_with_forged_summary_fails(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-tests.log").write_text(
        summary_log(expected_totals(), {"torn writes": (0, 6)}),
        encoding="utf-8",
    )

    result, validation = run_validator(output)

    suite = suite_check(validation)
    assert result.returncode != 0
    assert suite["passed"] is False
    assert suite["detail"].startswith("exit=0; incomplete summary: torn writes 0/6")
    assert f"[FAIL] {SUITE_LABEL}" in result.stdout


def test_printed_summary_before_the_suite_fails(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")
    full = summary_log(expected_totals(), {})
    (output / "protocol-tests.log").write_text(full + full, encoding="utf-8")

    result, validation = run_validator(output)

    suite = suite_check(validation)
    assert result.returncode != 0
    assert suite["passed"] is False
    assert "the area summary appears 2 times" in suite["detail"]


def test_zero_exit_without_summary_fails(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")
    (output / "protocol-tests.log").write_text("PROTOCOL_CONTRACT_TESTS failures=0\n", encoding="utf-8")

    _, validation = run_validator(output)

    suite = suite_check(validation)
    assert suite["passed"] is False
    assert "no area summary" in suite["detail"]