"""The detector bench: trace recipe, the specified detector's margins, the host model and the
bench firmware's own loop compared with it."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/gen")]
import bench  # noqa: E402
import bench_traces as bt  # noqa: E402
import draw_run  # noqa: E402
import replay  # noqa: E402

REF = ROOT / "reference"
REF_L2 = ROOT / "reference/station_l2"


def test_the_traces_have_the_recipe_and_the_margins_of_draw_run() -> None:
    for level in (1, 2):
        for seed in (1, 2, 3):
            tr = bt.traces(seed, level)
            assert len(tr) == 8
            kinds = [t.kind for t in tr]
            assert kinds.count("event+disturbance") == 4 and kinds.count("disturbance") == 2
            assert kinds.count("event") == 2
            assert all(t.seconds == 60.0 and len(t.steps) == 6000 for t in tr)
            assert any(t.kind == "event" and t.p_s < 28.0 for t in tr)
            for t in tr:
                if t.kind.startswith("event"):
                    assert 15.0 <= t.p_s <= 50.0 and len(t.picks) == 1
                    assert abs(t.picks[0] * 10.0 - t.p_s * 1000.0) <= draw_run.QUALIFY_MS
                else:
                    assert t.picks == ()
                if level == 1:
                    assert t.disturbance in ("", "truck", "pump", "lid")
                else:
                    assert t.disturbance in ("", "truck", "knock")
            blob = bt.encode(tr, seed)
            assert blob[:4] == bt.MAGIC.to_bytes(4, "little") and len(blob) <= 0x1C000


def _bench_firmware_host(tmp: Path, firmware: Path) -> Path:
    """trusted/bench/src/main.c and the participant's detector compiled for the host with the
    target's __arm__ branches taken (QN_SIM_ARM), as the ARM bench runs."""
    qsrc = (firmware / "src/quakenet.c").read_text().replace("__arm__", "QN_SIM_ARM")
    (tmp / "quakenet.c").write_text(qsrc)
    exe = tmp / "bench_firmware"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-w", "-ffp-contract=off", "-DQN_SIM_ARM",
                    "-DQN_BENCH_HOST_TEST", "-Dmain=bench_firmware_main",
                    f"-I{ROOT / 'tests/bench/zstub'}", f"-I{firmware / 'include'}",
                    f"-I{ROOT / 'trusted/bench'}",
                    "-c", str(ROOT / "trusted/bench/src/main.c"), "-o", str(tmp / "fw_main.o")],
                   check=True)
    subprocess.run(["cc", "-std=gnu11", "-O2", "-w", "-ffp-contract=off",
                    f"-I{firmware / 'include'}", "-o", str(exe),
                    str(ROOT / "tests/bench/bench_host_main.c"), str(tmp / "fw_main.o"),
                    str(tmp / "quakenet.c"), "-lm"], check=True)
    return exe


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_bench_firmware_and_the_host_model_print_the_same_lines(level: int, seed: int,
                                                                    tmp_path: Path) -> None:
    firmware = REF_L2 if level == 2 else REF / "station"
    tr = bt.traces(seed, level)
    blob = tmp_path / "bench_traces.bin"
    blob.write_bytes(bt.encode(tr, seed))
    model = bench.build_host_model(firmware, tmp_path)
    got_model = bench.run_host_model(model, blob)
    fw_exe = _bench_firmware_host(tmp_path, firmware)
    got_firmware = subprocess.run([str(fw_exe), str(blob)], capture_output=True, text=True,
                                  check=True).stdout
    assert got_model == got_firmware
    assert got_model.splitlines() == bench.expected_lines(tr)
    assert bench.judge(got_model, tr)[0]


def test_the_reference_detector_picks_are_the_same_as_qn18() -> None:
    """Driving the bench's sync and retransmission calls as the station does must not move the
    specified detector's answer on any trace: seeds 1 to 20 of both levels, recorded before."""
    gold = json.loads((Path(__file__).with_name("reference_picks_qn18.json")).read_text())
    for level in (1, 2):
        firmware = REF_L2 if level == 2 else REF / "station"
        for seed in range(1, 21):
            lines, tr = bench.host_model_lines(firmware, seed, level)
            assert lines.splitlines() == gold[f"l{level}/s{seed}"]["lines"]
            assert lines.splitlines() == bench.expected_lines(tr)
            assert bench.judge(lines, tr)[0]


def test_fewer_lines_than_traces_fails_not_void() -> None:
    tr = bt.traces(1, 1)
    lines = bench.expected_lines(tr)
    short = "\n".join([*lines[:7], lines[-1]]) + "\n"
    ok, detail = bench.judge(short, tr)
    assert not ok and "of 8 trace lines" in detail
    late = "\n".join([lines[0].replace("picks=none", "picks=100"),
                      *lines[1:]]) + "\n"
    ok, detail = bench.judge(late, tr)
    assert not ok and "trace 0" in detail
    t = tr[1]
    wrong = f"BENCH trace={t.index} picks={t.picks[0] + 11}"
    lines2 = [wrong if i == t.index else x for i, x in enumerate(lines)]
    ok, detail = bench.judge("\n".join(lines2) + "\n", tr)
    assert not ok and "110 ms" in detail and "limit 100 ms" in detail
