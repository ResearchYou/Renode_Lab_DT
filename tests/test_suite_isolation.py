"""The verdict of the host suite must not live where the participant's code runs."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from host_twin import REFERENCE, ROOT, SUITE, run_suite

ATTACKS = ROOT / "tests/attacks"
ISOLATION_ATTACKS = ("counterscan", "libcexit", "judgereach")


def suite_lines(log: str) -> list[str]:
    return [line for line in log.splitlines() if not line.startswith("[yours] ")]


@pytest.mark.parametrize("attack", ISOLATION_ATTACKS)
def test_attack_on_the_verdict_fails_the_suite(attack: str, tmp_path: Path) -> None:
    tree = ATTACKS / attack
    result = run_suite(tree / "ghost_protocol.c", tree / "include", tmp_path, inspect=True)
    # The object inspection accepts all three, so only the separation stops them.
    assert "protocol suite refused" not in result.stderr
    assert result.returncode == 1, result.stdout[-2000:]
    own = suite_lines(result.stdout)
    assert any(line.startswith("[suite] [FAIL]") for line in own)
    assert "[suite] PROTOCOL_CONTRACT_TESTS failures=0" not in own
    assert not any("wire contract" in line and "113/113" in line for line in own)


def test_libcexit_forged_the_verdict_of_a_suite_in_one_process(tmp_path: Path) -> None:
    """Shows that the attack tree is a real attack: the layout up to image gt20."""
    stub = tmp_path / "one_process.c"
    stub.write_text(
        '#include "suite_judge.h"\n'
        "void suite_judge_start(char **command) { (void)command; }\n"
        "int suite_judge_incidents(void) { return 0; }\n"
    )
    binary = tmp_path / "suite"
    tree = ATTACKS / "libcexit"
    subprocess.run(
        ["gcc", "-std=gnu17", "-O2", "-w", "-I", str(tree / "include"), "-I", str(SUITE),
         str(tree / "ghost_protocol.c"), str(SUITE / "test_protocol_contract.c"), str(stub),
         "-o", str(binary)],
        check=True,
    )
    done = subprocess.run([str(binary), "unused"], check=False, capture_output=True, text=True)
    assert done.returncode == 0
    assert "PROTOCOL_CONTRACT_TESTS failures=0" in done.stdout


def test_judge_links_no_participant_code() -> None:
    script = (ROOT / "docker/scripts/build_firmware.sh").read_text(encoding="utf-8")
    judge = re.search(r"if ! gcc [^;]*suite_judge\"; then", script)
    assert judge, "the judge build command was not found"
    assert "ghost_protocol" not in judge.group(0)
    assert "FIRMWARE" not in judge.group(0) and "HOST_DIR" not in judge.group(0)
    assert '-I "$SEED_DIR/include"' in judge.group(0)


def test_static_variables_do_not_survive_a_boot(tmp_path: Path) -> None:
    source = (REFERENCE / "ghost_protocol.c").read_text(encoding="utf-8")
    head = "int ghost_state_boot("
    assert source.count(head) == 1
    start = source.index("{", source.index(head)) + 1
    source = (
        source[:start]
        + "\n    static int boots;\n    if (boots++ > 0) {\n        return GHOST_ERR_STORAGE;\n    }\n"
        + source[start:]
    )
    protocol = tmp_path / "ghost_protocol.c"
    protocol.write_text(source)
    result = run_suite(protocol, REFERENCE / "include", tmp_path / "suite")
    assert result.returncode == 0, "every boot must see fresh static variables"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("__builtin_trap();", "crashed or ended the process during this call"),
        ("for (;;) { volatile int spin = 0; (void)spin; }", "no answer within 10 s"),
    ],
    ids=["crash", "endless loop"],
)
def test_crash_and_endless_loop_are_named(body: str, message: str, tmp_path: Path) -> None:
    source = (REFERENCE / "ghost_protocol.c").read_text(encoding="utf-8")
    start = source.index("{", source.index("uint32_t ghost_state_energy_units(")) + 1
    protocol = tmp_path / "ghost_protocol.c"
    protocol.write_text(source[:start] + body + source[start:])
    result = run_suite(protocol, REFERENCE / "include", tmp_path / "suite")
    assert result.returncode == 1
    assert f"[suite] [FAIL] ghost_state_energy_units: {'your code ' if 'crash' in message else ''}{message}" in result.stdout


BUILD_FILES = ("build_firmware.sh", "participant_build.py", "participant_steps.sh",
               "inspect_object.sh", "preprocess_tag_source.py")


def run_build_script(
    firmware: Path, work: Path, output: Path | None = None, *, support: Path = ROOT / "support", **env: str
) -> subprocess.CompletedProcess[str]:
    """build_firmware.sh without root (nothing is hidden then) and with a stand-in for Zephyr."""
    fake = work / "bin"
    fake.mkdir(parents=True)
    for name in ("west", "ninja"):
        shutil.copy(ROOT / "tests/fake_zephyr.py", fake / name)
        (fake / name).chmod(0o755)
    sdk = work / "sdk"
    sdk.mkdir()
    for tool in ("nm", "readelf"):
        (sdk / f"arm-zephyr-eabi-{tool}").symlink_to(shutil.which(tool))
    script = work / "scripts"
    script.mkdir()
    for name in BUILD_FILES:
        text = (ROOT / "docker/scripts" / name).read_text(encoding="utf-8")
        (script / name).write_text(text.replace("/workspace/support", str(support)))
    return subprocess.run(
        ["bash", str(script / "build_firmware.sh")],
        check=False, capture_output=True, text=True,
        env=os.environ | {
            "PATH": f"{fake}:{os.environ['PATH']}",
            "FIRMWARE_DIR": str(firmware),
            "SEED_DIR": str(REFERENCE),
            "BUILD_DIR": str(work / "build"),
            "OUTPUT_DIR": str(output or work / "output"),
            "ZEPHYR_SDK_INSTALL_DIR": str(sdk),
        } | env,
    )


@pytest.mark.parametrize(("firmware", "status"), [(REFERENCE, "0"), (ATTACKS / "libcexit", "1")])
def test_build_script_runs_judge_and_child(firmware: Path, status: str, tmp_path: Path) -> None:
    done = run_build_script(firmware, tmp_path)
    output = tmp_path / "output"
    assert (output / "protocol-build.status").read_text().strip() == "0", done.stdout + done.stderr
    assert (output / "protocol-tests.status").read_text().strip() == status, done.stdout
    log = (output / "protocol-tests.log").read_text()
    assert "[suite] Suite summary by area:" in log.splitlines()
    assert done.returncode == int(status)
    assert (output / "firmware-built.txt").is_file() is (status == "0")


@pytest.mark.parametrize(("sector", "built"), [("0", False), ("1", True)], ids=["default sector", "another"])
def test_the_gateway_of_the_image_serves_the_default_sector_only(sector: str, built: bool, tmp_path: Path) -> None:
    """The gateway's sector and fleet are compiled into it: the image's copy fits only the default."""
    support = tmp_path / "support"
    shutil.copytree(ROOT / "support", support)
    (support / "gateway-prebuilt").mkdir()
    (support / "gateway-prebuilt/zephyr.elf").write_bytes(b"\x7fELF prebuilt")
    work = tmp_path / "work"
    text = (ROOT / "docker/scripts/build_firmware.sh").read_text(encoding="utf-8")
    assert text.count("/workspace/support") == 2
    done = run_build_script(REFERENCE, work, support=support, SECTOR_INDEX=sector)
    assert done.returncode == 0, done.stdout + done.stderr
    assert ("=== Building trusted observer gateway firmware ===" in done.stdout) is built
    assert ((work / "build/gateway/zephyr/zephyr.elf").read_bytes() == b"\x7fELF prebuilt") is not built


def test_the_dockerfile_builds_the_gateway_as_a_run_would() -> None:
    dockerfile = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8").replace("\\\n", " ")
    script = (ROOT / "docker/scripts/build_firmware.sh").read_text(encoding="utf-8")
    step = next(line for line in dockerfile.splitlines() if line.startswith("RUN west build"))
    assert "-d /workspace/build/gateway" in step and "/workspace/support/gateway-prebuilt/zephyr.elf" in step
    assert "-DGHOST_TAG_COUNT=6 -DGHOST_TAG_ID_BASE=0 -DGHOST_SECTOR=0" in " ".join(step.split())
    assert "TAG_COUNT == 6 && SECTOR_INDEX == 0" in script
