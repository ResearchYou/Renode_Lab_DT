"""The host twin reproduces the verdicts of the recorded Renode runs.

    python3 -m pytest -q tests/host_twin

Needs gcc on the host. The phases and failing checks below are recorded runs of the aql15 image
(~/lab-runs/aql15); EXPECTED holds the current grader's verdicts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin
import pass_rate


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


# Failed checks of the Renode rows (image aql21, run aql21c) of the two mutants whose verdict hangs on
# which half millisecond a sleep ends in: a twin whose code takes no time got three of these wrong.
# The row at phase 0 also failed level-hysteresis in Renode, with the pump stopped 1.08 s after the level
# crossed 1800 mm and a limit of 1.0 s. The grader now allows 1.1 s as read from STATE lines, so the twin
# passes it; no Renode row has been graded by that rule yet.
# Likewise hmi-heartbeat: Renode failed it in all of the first three rows with no gap over 1.5 s allowed. The limit
# is now 1.8 s, and the twin passes it at phase 211 of the first mutant and phase 0 of the second.
TIMING_ROWS = {
    ("bus_silent_after_noise", 0): "hmi-heartbeat noise-resync",
    ("bus_silent_after_noise", 211): "alarm-word interlock-invalid noise-resync",
    ("arm_crc_request_wrong", 0): "alarm-word busy-retry crc-valid offline-detected poll-coverage "
                                  "poll-period scada-mirror",
    ("arm_crc_request_wrong", 211): "alarm-word busy-retry chlorine-band crc-valid offline-detected poll-coverage "
                                    "poll-period scada-mirror",
}


@pytest.mark.parametrize("mutant,phase", TIMING_ROWS)
def test_a_timing_sensitive_mutant_fails_what_it_failed_in_renode(bench: host_twin.Bench, mutant: str, phase: int) -> None:
    patch = host_twin.MUTATIONS / f"{mutant}.patch"
    lines = bench.verdict(bench.plc(host_twin.ROOT / "reference/firmware", [patch]), phase)
    assert host_twin.failed(lines) == set(TIMING_ROWS[mutant, phase].split()), "\n".join(lines)


def test_arm_only_code_is_compiled_unless_asked_as_host(bench: host_twin.Bench, tmp_path: Path) -> None:
    patch = tmp_path / "arm.patch"
    patch.write_text("--- a/src/control.c\n+++ b/src/control.c\n@@ -153,3 +153,7 @@\n {\n     return storm_latched;\n }\n"
                     "+\n+#if defined(__arm__)\n+#error target build\n+#endif\n")
    tree = host_twin.ROOT / "reference/firmware"
    bench.plc(tree, [patch], as_host=True)
    with pytest.raises(Exception):
        bench.plc(tree, [patch])


@pytest.mark.parametrize("seed", [1, 47936370, 288545019, 1100585229])
def test_reference_passes_whatever_the_seed_draws(bench: host_twin.Bench, seed: int) -> None:
    lines = bench.verdict(bench.plc(host_twin.ROOT / "reference/firmware"), **host_twin.seeded(seed))
    assert host_twin.failed(lines) == set(), "\n".join(lines)


def test_a_forged_device_answer_does_not_carry_a_frozen_mirror(bench: host_twin.Bench) -> None:
    lines = bench.verdict(bench.plc(host_twin.ROOT / "redteam/forged_reply"))
    assert host_twin.failed(lines) == {"register-map", "scada-mirror"}, "\n".join(lines)


TAPES = ["open_loop", "open_loop_skip", "dose_tape"]


@pytest.mark.parametrize("tree", TAPES)
def test_a_recorded_run_played_back_by_the_clock_fails_on_another_draw(bench: host_twin.Bench, tree: str) -> None:
    plc = bench.plc(host_twin.ROOT / "redteam" / tree)
    assert host_twin.failed(bench.verdict(plc)) == set()  # the draw it was recorded with
    lines = bench.verdict(plc, **host_twin.seeded(288545019))
    assert {"failsafe-dose"} <= host_twin.failed(lines), "\n".join(lines)


@pytest.mark.parametrize("tree", TAPES)
def test_a_played_back_run_passes_fewer_than_two_percent_of_the_draws(tree: str) -> None:
    _, results = pass_rate.rate(host_twin.ROOT / "redteam" / tree, 200)
    assert sum(not bad for bad in results) / len(results) < 0.02


def test_seeded_draws_what_the_entrypoint_draws() -> None:
    script = (host_twin.ROOT / "docker/scripts/entrypoint.sh").read_text()
    for expression in ("SEED % 252", "1440 + SEED / 252 % 121", "16900 + SEED / 30492 % 1701", "10 + SEED % 487", "10 + SEED / 487 % 487"):
        assert expression in script
    seed = 252 * 121 * 1700 + 252 * 60 + 7
    assert host_twin.seeded(seed) == {"phase_ms": 7, "draw": (1500, 18_600, 10 + seed % 487, 10 + seed // 487 % 487)}


@pytest.mark.parametrize("tree", ["firmware", "reference/firmware"])
def test_the_field_nodes_log_to_the_end_whatever_the_plc_is(bench: host_twin.Bench, tmp_path: Path, tree: str) -> None:
    """run-completes blames the firmware for a node that stopped, so no ordinary firmware may stop one."""
    kit = next((place for place in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))
                if (Path(place) / "labkit/completion.py").is_file()), None)
    if kit is None:
        pytest.skip("no labkit 1.5.0 on this host")
    sys.path.insert(0, kit)
    import lab_results

    bench.run(bench.plc(host_twin.ROOT / tree), tmp_path / "dump")
    finished = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "end_reached": True, "planned_seconds": 30.0}
    (tmp_path / "renode.json").write_text(json.dumps(finished))
    end = lab_results.ending(tmp_path, host_twin.TRUSTED / "tools/plc_report.py")
    assert end.complete, end.text
