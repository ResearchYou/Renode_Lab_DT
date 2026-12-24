"""The host twin reproduces the verdicts of the recorded Renode runs.

    python3 -m pytest -q tests/host_twin

Needs gcc on the host. The phases and failing checks below are recorded runs of the aql15 image
(~/lab-runs/aql15); EXPECTED holds the current grader's verdicts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin


@pytest.fixture(scope="module")
def bench():
    bench = host_twin.Bench()
    yield bench
    bench.close()


@pytest.mark.parametrize("phase", [0, 83, 149, 211])
def test_reference_passes(bench: host_twin.Bench, phase: int) -> None:
    lines = bench.verdict(bench.plc(host_twin.ROOT / "reference/firmware"), phase)
    assert host_twin.failed(lines) == set(), "\n".join(lines)


def test_mirror_that_skips_polls_fails_the_mirror_check(bench: host_twin.Bench) -> None:
    patch = host_twin.MUTATIONS / "mirror_stale.patch"
    lines = bench.verdict(bench.plc(host_twin.ROOT / "reference/firmware", [patch]))
    assert host_twin.failed(lines) == {"scada-mirror"}


def test_arm_only_code_is_compiled_unless_asked_as_host(bench: host_twin.Bench, tmp_path: Path) -> None:
    patch = tmp_path / "arm.patch"
    patch.write_text("--- a/src/control.c\n+++ b/src/control.c\n@@ -153,3 +153,7 @@\n {\n     return storm_latched;\n }\n"
                     "+\n+#if defined(__arm__)\n+#error target build\n+#endif\n")
    tree = host_twin.ROOT / "reference/firmware"
    bench.plc(tree, [patch], as_host=True)
    with pytest.raises(Exception):
        bench.plc(tree, [patch])
