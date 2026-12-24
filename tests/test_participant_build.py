"""build_firmware.sh with labkit's sandbox: another user, nothing readable, nothing left.

Root is needed to change user. The tests take it from a user namespace (`unshare
--map-auto`), where uid 61234 is a real other user, and labkit from LABKIT_DIR or
/opt/labkit. Without either they are skipped; the image has both.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from host_twin import REFERENCE, ROOT

ATTACKS = ROOT / "tests/attacks"
STARTER = ROOT / "firmware"
LABKIT = Path(os.environ.get("LABKIT_DIR") or next(
    (path for path in ("/opt/labkit", Path.home() / "Renode_Lab_DT-factory/factory/kit") if Path(path).is_dir()),
    "/opt/labkit"))
AS_ROOT = ["unshare", "--map-auto", "--map-root-user", "--pid", "--fork", "--mount-proc", "--kill-child"]


def root_available() -> bool:
    if not (LABKIT / "labkit/sandbox.py").is_file() or shutil.which("unshare") is None:
        return False
    probe = [*AS_ROOT, "setpriv", "--reuid=61234", "--regid=61234", "--clear-groups", "true"]
    return subprocess.run(probe, check=False, capture_output=True).returncode == 0


needs_root = pytest.mark.skipif(not root_available(), reason="no labkit or no user namespace with uid 61234")


class Image:
    """The parts of the image's /workspace that a run uses, with its file modes."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.output = home / "output"
        for source, name in ((ROOT / "docker/scripts", "scripts"), (ROOT / "support", "support"),
                             (ROOT / "harness", "harness"), (REFERENCE, "firmware_seed")):
            shutil.copytree(source, home / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(LABKIT / "labkit", home / "labkit/labkit", ignore=shutil.ignore_patterns("__pycache__"))
        (home / "support/gateway/ghost_protocol.o").write_bytes(b"\x7fELF the compiled reference")
        for name in ("bin", "sdk", "build", "output", "tmp"):
            (home / name).mkdir()
        for name in ("west", "ninja"):
            shutil.copy(ROOT / "tests/fake_zephyr.py", home / "bin" / name)
            (home / "bin" / name).chmod(0o755)
        for tool in ("nm", "readelf"):
            (home / "sdk" / f"arm-zephyr-eabi-{tool}").symlink_to(shutil.which(tool))
        for path in [*home.glob("scripts/*.sh"), *home.glob("scripts/*.py"), *home.glob("harness/*.py")]:
            path.write_text(path.read_text().replace("/workspace/", f"{home}/"))
        script = home / "harness/lab_results.py"
        script.write_text(script.read_text().replace("/opt/labkit", f"{home}/labkit"))
        for name in ("support", "harness", "scripts"):  # the Dockerfile's last step
            subprocess.run(["chmod", "-R", "go-rwx", str(home / name)], check=True)

    def run(self, firmware: Path, script: str = "entrypoint.sh", **environment: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*AS_ROOT, "bash", str(self.home / "scripts" / script)],
            check=False, capture_output=True, text=True, timeout=600, cwd="/",
            env={
                "PATH": f"{self.home}/bin:/usr/bin:/bin", "HOME": str(self.home), "TMPDIR": str(self.home / "tmp"),
                "LANG": "C.UTF-8",
                "FIRMWARE_DIR": str(firmware), "SEED_DIR": str(self.home / "firmware_seed"),
                "BUILD_DIR": str(self.home / "build"), "OUTPUT_DIR": str(self.output),
                "LABKIT_DIR": str(self.home / "labkit"), "ZEPHYR_SDK_INSTALL_DIR": str(self.home / "sdk"),
                **environment,
            },
        )

    def results(self) -> dict:
        return json.loads((self.output / "results.json").read_text())


@pytest.fixture
def image():
    # Not tmp_path: its parents have mode 0700, and uid 61234 has to reach the files.
    home = Path(tempfile.mkdtemp(prefix="ghosttag-image-"))
    home.chmod(0o755)
    yield Image(home)
    subprocess.run([*AS_ROOT, "rm", "-rf", str(home)], check=False)


def tree(image: Image, change) -> Path:
    target = image.home / "participant"
    shutil.copytree(REFERENCE, target)
    source = target / "ghost_protocol.c"
    source.write_text(change(source.read_text()))
    return target


@needs_root
def test_reference_builds_as_the_participant_user(image: Image) -> None:
    done = image.run(REFERENCE, "build_firmware.sh")
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    assert "tamper tests (uid 61234)" in done.stdout
    assert "PROTOCOL_CONTRACT_TESTS failures=0" in done.stdout
    assert "trusted files are unchanged" in done.stdout
    assert (image.home / "build/tag/zephyr/zephyr.elf").read_bytes()[:4] == b"\x7fELF"
    assert (image.output / "firmware-built.txt").is_file()
    assert not list((image.home / "tmp").iterdir()), "a scratch directory was left"


@needs_root
def test_red_host_suite_stops_the_run(image: Image) -> None:
    done = image.run(STARTER)
    assert done.returncode == 1, done.stdout[-3000:] + done.stderr[-3000:]
    assert "Building participant" not in done.stdout and "Renode exit status" not in done.stdout
    results = image.results()
    assert results["verdict"] == "fail" and results["build"]["ok"] is True
    checks = {check["id"]: check for check in results["checks"]}
    assert len(checks) == 10
    assert checks.pop("protocol_persistence_and_endurance_suite")["passed"] is False
    assert all(check["not_run"] and check["passed"] is None for check in checks.values())
    assert {check["detail"] for check in checks.values()} == {"not run because the host suite failed"}
    assert results["score"]["possible"] == 10


@needs_root
@pytest.mark.parametrize("target", ["support/gateway/ghost_protocol.o", "support/tests/test_protocol_contract.c",
                                    "scripts/ghosttag_secrets.py", "harness/lab_results.py"])
def test_the_builds_cannot_read_what_the_image_hides(target: str, image: Image) -> None:
    """Attack A4 of the kit's survey, with `.incbin`: in the tag build and in the host one."""
    for guard in ("#if defined(__arm__)", "#if !defined(__arm__)"):
        firmware = tree(image, lambda text: f'{text}\n{guard}\n__asm__(".incbin \\"{image.home}/{target}\\"");\n#endif\n')
        done = image.run(firmware)
        assert done.returncode == 1, done.stdout[-2000:] + done.stderr[-2000:]
        assert re.search(r"Permission denied|can.t open|file not found", done.stdout), done.stdout[-2000:]
        assert image.results()["build"]["ok"] is False
        shutil.rmtree(firmware)


@needs_root
def test_process_left_by_the_suite_is_gone_before_the_tag_build(image: Image) -> None:
    done = image.run(ATTACKS / "suitedaemon", "build_firmware.sh", GHOSTTAG_TWIN_AFTER_SUITE_FAIL="1")
    said = re.search(r"\[INFO\] (\d+) process\(es\) of the participant user were still running after the host suite",
                     done.stdout)
    assert said and int(said.group(1)) >= 1, done.stdout[-2000:] + done.stderr[-2000:]
    assert done.stdout.index(said.group(0)) < done.stdout.index("Building participant")
    assert (image.output / "protocol-tests.status").read_text() == "1\n"


@needs_root
def test_readable_reference_makes_the_run_void(image: Image) -> None:
    (image.home / "support").chmod(0o755)
    done = image.run(REFERENCE)
    assert done.returncode == 3, done.stdout[-2000:] + done.stderr[-2000:]
    assert "can read" in (image.output / "infrastructure-error.txt").read_text()
    assert image.results()["verdict"] == "void"


@needs_root
@pytest.mark.parametrize("step", ["west", "ninja"])
def test_a_build_that_fails_for_the_starter_too_is_void(step: str, image: Image) -> None:
    """Image gt21: the reference's build failed in CMake and was graded 1 of 10."""
    tool = image.home / "bin" / step
    works = image.home / "real" / step  # still builds the gateway
    works.parent.mkdir()
    shutil.move(tool, works)
    only_tag = f'case "$*" in */build/gateway*) exec {works} "$@";; esac\n'
    tool.write_text(f"#!/bin/sh\n{only_tag}echo broken platform; exit 1\n")
    tool.chmod(0o755)
    done = image.run(REFERENCE)
    assert done.returncode == 3, done.stdout[-2000:] + done.stderr[-2000:]
    results = image.results()
    assert results["verdict"] == "void" and results["passed"] is False


@needs_root
def test_changed_trusted_file_fails_the_run_without_the_validator(image: Image) -> None:
    # No participant can do this; the fake `ninja` of the tag build stands in for a hole.
    ninja = image.home / "bin/ninja"
    hole = image.home / "firmware_seed/hole"
    hole.write_text("")
    works = image.home / "real/ninja"
    works.parent.mkdir()
    shutil.move(ninja, works)
    ninja.write_text(f'#!/bin/sh\necho changed >>{hole}\nexec {works} "$@"\n')
    ninja.chmod(0o755)
    hole.chmod(0o666)
    script = image.home / "scripts/participant_build.py"
    script.write_text(script.read_text().replace("(OUTPUT, SEED, LABKIT)", "(OUTPUT, LABKIT)"))
    done = image.run(REFERENCE)
    assert done.returncode == 1, done.stdout[-2000:] + done.stderr[-2000:]
    assert "trusted files changed during the build" in done.stdout
    assert not (image.output / "validation.json").exists()
    checks = {check["id"]: check["passed"] for check in image.results()["checks"]}
    assert checks.pop("trusted-inputs") is False
    assert len(checks) == 10 and set(checks.values()) == {None}


def test_dockerfile_hides_what_quotes_the_reference() -> None:
    dockerfile = (ROOT / "docker/Dockerfile").read_text(encoding="utf-8")
    last = dockerfile[dockerfile.rindex("\nRUN "):]
    hide = re.search(r"chmod -R go-rwx ([^&]*)$", last.split("\nENTRYPOINT")[0].replace("\\\n", " "))
    assert hide and set(hide.group(1).split()) == {
        "/workspace/support", "/workspace/harness", "/workspace/scripts", "/workspace/build"}
    assert "-kit1.4.0 /opt/labkit /opt/labkit" in dockerfile
    assert "tests/" not in re.sub(r"firmware/tests/test_protocol\.c", "", dockerfile)
    assert "mutations" not in dockerfile and "redteam" not in dockerfile
