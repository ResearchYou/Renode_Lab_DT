"""The object of the tag build is inspected with the rules of the host object.

The native compiler with -D__arm__ stands in for the ARM one: the code behind
`#if defined(__arm__)` is what the host inspection never saw.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from host_twin import REFERENCE, SCRIPTS

SOURCE = (REFERENCE / "ghost_protocol.c").read_text(encoding="utf-8")


def inspect(source: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    firmware = tmp_path / "firmware"
    (firmware / "include").mkdir(parents=True)
    (firmware / "ghost_protocol.c").write_text(source)
    (firmware / "include/ghost_protocol.h").write_bytes(
        (REFERENCE / "include/ghost_protocol.h").read_bytes()
    )
    obj, preprocessed = tmp_path / "x.o", tmp_path / "x.i"
    command = ["gcc", "-std=gnu17", "-O2", "-w", "-fno-stack-protector", "-U_FORTIFY_SOURCE",
               "-D__arm__", "-I", str(firmware / "include"), "-c",
               str(firmware / "ghost_protocol.c"), "-o", str(obj)]
    subprocess.run(command, check=True)
    database = tmp_path / "compile_commands.json"
    database.write_text(json.dumps([
        {"directory": str(tmp_path), "file": "/elsewhere/main.c", "command": "false"},
        {"directory": str(tmp_path), "file": str(firmware / "ghost_protocol.c"),
         "command": " ".join(command)},
    ]))
    subprocess.run(
        [sys.executable, str(SCRIPTS / "preprocess_tag_source.py"), str(database), str(preprocessed)],
        check=True,
    )
    return subprocess.run(
        ["bash", "-c", 'source "$1"; inspect_tag_object "$2" "$3" "$4" ""', "inspect",
         str(SCRIPTS / "inspect_object.sh"), str(obj), str(firmware), str(preprocessed)],
        check=False, capture_output=True, text=True,
    )


def test_reference_and_printf_are_accepted(tmp_path: Path) -> None:
    source = SOURCE.replace("#include <string.h>", "#include <stdio.h>\n#include <string.h>", 1)
    anchor = "    if (state == NULL) {\n        return UINT32_MAX;"
    assert source.count(anchor) == 1
    source = source.replace(anchor, '    printf("energy\\n");\n' + anchor)
    result = inspect(source, tmp_path)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        ("void printk(const char *f, ...);\nint ghost_payload_epoch_x(void);\n"
         "static void __attribute__((used)) say(void) { printk(\"GHOST_TAG_READY\"); }\n",
         "uses undefined symbol printk"),
        ("static void __attribute__((constructor)) early(void) { __builtin_trap(); }\n", "has section .init_array"),
        ("int k_sleep_hook;\n", "defines global symbol k_sleep_hook"),
        ("static void __attribute__((used)) stop(void) { __asm__ volatile(\"nop\"); }\n",
         "uses inline assembly"),
    ],
    ids=["printk", "constructor", "global", "assembly"],
)
def test_code_only_the_arm_build_sees_is_refused(extra: str, reason: str, tmp_path: Path) -> None:
    result = inspect(SOURCE + "\n#if defined(__arm__)\n" + extra + "#endif\n", tmp_path)
    assert result.returncode == 1
    assert "[ERROR] protocol suite refused: tag build:" in result.stderr
    assert reason in result.stderr


def test_preprocess_script_fails_without_a_compile_command(tmp_path: Path) -> None:
    database = tmp_path / "compile_commands.json"
    database.write_text("[]")
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "preprocess_tag_source.py"), str(database), str(tmp_path / "o")],
        check=False, capture_output=True,
    )
    assert done.returncode != 0


def test_build_script_inspects_the_tag_object_before_the_twin_can_start() -> None:
    script = (SCRIPTS / "participant_build.py").read_text(encoding="utf-8")
    steps = script[script.index("def tag_firmware"):script.index("def trusted_files_changed")]
    assert (
        steps.index("zephyr_build(box, SNAPSHOT")
        < steps.index('"inspect-tag"')
        < steps.index('box.fetch("tag/zephyr/zephyr.elf"')
    )
