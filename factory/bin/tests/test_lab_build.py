"""`lab build` says which commit an image is: the client with ssh and rsync replaced by stubs."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1] / "lab"
# ssh HOST lab-remote --args-b64 X: keep the arguments, answer like lab-remote.
SSH = r"""#!/usr/bin/env python3
import base64, json, os, sys
argv = json.loads(base64.b64decode(sys.argv[sys.argv.index("--args-b64") + 1]))
open(os.environ["HOME"] + "/argv.json", "w").write(json.dumps(argv))
code = int(os.environ.get("FAKE_EXIT", "0"))
print("last lines of the build log")
print(json.dumps({"command": "build", "ok": code == 0, "image": "h:5000/renode-lab/x:t1"}, sort_keys=True))
sys.exit(code)
"""


@pytest.fixture
def build(tmp_path: Path):
    for name, text in (("ssh", SSH), ("rsync", "#!/bin/sh\n"), ("sleep", "#!/bin/sh\n")):
        (tmp_path / "stubs").mkdir(exist_ok=True)
        (tmp_path / "stubs" / name).write_text(text)
        (tmp_path / "stubs" / name).chmod(0o755)
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.c").write_text("int a;\n")
    (tmp_path / "src/docker").mkdir()
    (tmp_path / "src/docker/Dockerfile").write_text("ARG BASE\nFROM x AS y\nARG LEVEL=1\n")

    def run(*extra: str, **env: str) -> tuple[subprocess.CompletedProcess, dict[str, str] | None]:
        (tmp_path / "argv.json").unlink(missing_ok=True)
        done = subprocess.run(["bash", str(LAB), "build", "src", "--image", "renode-lab/x:t1", *extra], cwd=tmp_path,
                              capture_output=True, text=True, timeout=60,
                              env={**os.environ, "HOME": str(tmp_path), "PATH": f"{tmp_path}/stubs:{os.environ['PATH']}",
                                   "GIT_CEILING_DIRECTORIES": str(tmp_path), **env})
        if not (tmp_path / "argv.json").exists():
            return done, None
        argv = json.loads((tmp_path / "argv.json").read_text())
        return done, {argv[i]: argv[i + 1] for i in range(1, len(argv) - 1) if argv[i].startswith("--")}
    return run


def git(tree: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def checkout(tmp_path: Path, build) -> str:
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
        git(tmp_path / "src", *args)
    return git(tmp_path / "src", "rev-parse", "HEAD")


def test_a_clean_checkout_names_its_commit(build, checkout: str) -> None:
    done, sent = build("--build-arg", "LEVEL=2")
    assert done.returncode == 0, done.stderr
    assert (sent["--revision"], sent["--dirty"], sent["--build-arg"]) == (checkout, "false", "LEVEL=2")
    assert build("--revision", checkout[:9])[1]["--revision"] == checkout


def test_an_argument_the_dockerfile_does_not_declare_is_refused(build) -> None:
    done, sent = build("--build-arg", "BASE=z", "--build-arg", "LAB_LEVEL=2")
    assert done.returncode == 2 and sent is None and "no ARG LAB_LEVEL (it has: BASE LEVEL )" in done.stderr
    done, sent = build("--dockerfile", "docker/Dockerfile.ide")
    assert done.returncode == 2 and sent is None and "no src/docker/Dockerfile.ide" in done.stderr


def test_a_changed_checkout_or_another_commit_is_dirty(build, checkout: str, tmp_path: Path) -> None:
    git(tmp_path / "src", "commit", "--allow-empty", "-qm", "y")
    assert build("--revision", checkout)[1]["--dirty"] == "true"
    (tmp_path / "src/new.c").write_text("")
    assert build()[1]["--dirty"] == "true"


def test_a_revision_the_checkout_does_not_have_stops_before_the_upload(build, checkout: str) -> None:
    done, sent = build("--revision", "f" * 40)
    assert done.returncode == 2 and sent is None and "no commit of src" in done.stderr


def test_an_unpacked_archive_has_the_callers_word(build) -> None:
    sent = build("--revision", "6226191")[1]
    assert (sent["--revision"], sent["--dirty"]) == ("6226191", "unknown")
    assert "--revision" not in build()[1]
    done, sent = build("--revision", "main")
    assert done.returncode == 2 and sent is None


def test_the_result_line_is_printed_and_kept(build, tmp_path: Path) -> None:
    done, _ = build()
    record, = (tmp_path / "lab-runs/_builds").glob("*.json")
    assert record.name.startswith("x-t1-2") and done.stdout == "last lines of the build log\n" + record.read_text()
    assert json.loads(record.read_text())["image"] == "h:5000/renode-lab/x:t1"


def test_a_failed_build_keeps_its_exit_code(build) -> None:
    assert build(FAKE_EXIT="1")[0].returncode == 1


def test_a_home_that_cannot_be_written_fails_no_build(build, tmp_path: Path) -> None:
    (tmp_path / "lab-runs").write_text("not a directory")
    done, _ = build()
    assert done.returncode == 0 and "could not keep the build record" in done.stderr
