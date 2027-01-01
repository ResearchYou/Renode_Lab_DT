"""What the Dockerfile puts in the grading image, read from its text: no image is built here."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = (ROOT / "docker/Dockerfile").read_text()
CODE = "\n".join(line for line in DOCKERFILE.splitlines() if not line.startswith("#"))
IGNORED = (ROOT / ".dockerignore").read_text().split()


def test_the_base_has_the_sandbox_kit() -> None:
    assert re.search(r"^FROM \S+/renode-lab/base:\S+-kit1\.10\.0$", CODE, re.M)


def test_the_trusted_node_is_built_in_the_image_and_closed_to_others() -> None:
    assert CODE.index("labkit.prebuilt save /workspace/harness/prebuilt field_node") < CODE.index("chmod -R go-rwx /workspace/harness")


def test_nothing_that_quotes_the_reference_is_copied() -> None:
    copied = re.findall(r"^COPY (?:--\S+ )*(\S+) ", CODE, re.M)
    assert not [path for path in copied if path.startswith(("reference", "redteam", "tests", "."))]
    # trusted/ is copied whole, so its parts with solutions are kept out of the build context
    assert {"trusted/mutations/", "trusted/tools/tests/", "trusted/tests/"} <= set(IGNORED)
    # and only the chosen level's directory: levels/2 holds the control functions of level 1
    assert [path for path in copied if path.startswith("levels")] == ["levels/${LEVEL}/"]
    assert [path.name for path in (ROOT / "levels/1").iterdir()] == ["LEVEL"]


def test_the_harness_is_closed_to_other_users_last() -> None:
    last_copy = CODE.rindex("\nCOPY ")
    assert CODE.index("chmod -R go-rwx /workspace/harness") > last_copy
    assert "0777" not in CODE and "a+w" not in CODE


def test_the_ide_image_has_the_compiler_the_host_suite_calls() -> None:
    installed = (ROOT / "docker/Dockerfile.ide").read_text().split("--no-install-recommends", 1)[1].split("&&", 1)[0].split()
    for suite in ("firmware/tests/run.sh", "levels/2/firmware/tests/run.sh"):
        assert re.search(r"^(CC=\()?gcc ", (ROOT / suite).read_text(), re.M)
    assert {"gcc", "libc6-dev"} <= set(installed)
