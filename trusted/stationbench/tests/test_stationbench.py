"""The station-bench modules the grader imports: the RESD samples, the time-axis formula and the
per-trace judgement on a synthetic n7 log."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "trusted/stationbench"), str(ROOT / "trusted/gen"),
                str(ROOT / "trusted/tools")]
import bench_traces as bt  # noqa: E402
import judge_run  # noqa: E402
import make_run  # noqa: E402
import resd  # noqa: E402

# The drift draw of seed 1, as qn20 measured it.
SEED1_PPM = {"S1": -117, "S2": 252, "S3": 230, "S4": 362, "S5": -228, "S6": -180}


def test_the_resd_of_a_trace_decodes_to_the_bench_samples_exactly(tmp_path: Path) -> None:
    summary = make_run.write_runs(tmp_path, 1, 1, n7=tmp_path / "n7.elf",
                                  station_elf=tmp_path / "station.elf",
                                  gen_resc=ROOT / "trusted/tools/gen_resc.py",
                                  drift_ppm=SEED1_PPM)
    traces = bt.traces(1, 1)
    assert len(summary["runs"]) == 2 and len(traces) == 8
    for run in summary["runs"]:
        for k, ti in zip(run["stations"], run["traces"]):
            blocks = resd.read_acceleration(Path(run["resd"][f"S{k}"]))
            assert len(blocks) == 1
            assert blocks[0].samples_ug == make_run.resd_samples(traces[ti])
            assert blocks[0].samples_ug == [(0, 0, bt.ug_of_steps(s)) for s in traces[ti].steps]


def test_the_time_axis_formula_on_the_three_stations_qn20_gives_numbers_for() -> None:
    # qn20.md: S2's pick at pick_t_us=30,724,000 with boot 1.2 s and 252 ppm is trace sample
    # 3073 (naive /10000 is 3072, ignoring skip/boot is 2952); S4's 17,825,000 -> 1783 and
    # S6's 22,035,400 -> 2203 (the specified detector's answers on traces 3 and 5).
    assert judge_run.to_trace_index(30_724_000, 2, 252) == 3073
    assert judge_run.to_trace_index(17_825_000, 4, 362) == 1783
    assert judge_run.to_trace_index(22_035_400, 6, -180) == 2203
    # Without the boot offset, skip and drift correction the same pick looks 121 samples early.
    assert 30_724_000 // 10_000 == 3072
    assert 30_724_000 // 10_000 - 120 == 2952


def _pick_us(index: int, station: int, ppm: int) -> int:
    boot_ms = judge_run.gen_resc.BOOT_OFFSET_MS[station]
    return round(boot_ms * 1000 + judge_run.CTRL_DELAY_US
                 + (index - boot_ms // 10) * 10_000 * (1.0 - ppm * 1e-6))


def _synthetic(root: Path, layout: str = "bench") -> Path:
    traces = bt.traces(1, 1)
    layout_runs = judge_run.AUDIT_LAYOUT if layout == "audit" else judge_run.BENCH_LAYOUT
    for name, stations, trace_ids, judged in layout_runs:
        d = root / name
        d.mkdir(parents=True)
        (d / "truth.json").write_text(json.dumps(
            {"stations": {s: {"drift_ppm": SEED1_PPM[s]} for s in SEED1_PPM}}, indent=2) + "\n")
        lines = ["N7 boot role=0x514e007 origin_ms=20000 f5_origin_ms=20000 flags=0x80000000 nacks=0x0"]
        for k, ti in zip(stations, trace_ids):
            if judged is not None and k not in judged:
                continue
            for i, w in enumerate(traces[ti].picks):
                us = _pick_us(w, k, SEED1_PPM[f"S{k}"])
                lines.append(
                    f"N7 t={us + 1_000_000} rx type=PICK src={k} seq={k} len=13 crc=ok "
                    f"slot={k} off_us=2500 air_us=13546 pick_t_us={us} peak_ug10=0")
        (d / "n7.log").write_text("\n".join(lines) + "\n")
    return root


def test_judge_on_a_synthetic_n7_log(tmp_path: Path) -> None:
    root = _synthetic(tmp_path / "good")
    res = judge_run.judge_result(root, 1, 1)
    assert res["ok"] and res["right"] == 8 and res["wrong"] == []
    assert res["detail"] == "traces=8 picks=6"
    assert judge_run.judge(root, 1, 1) == 0

    # Drop the one PICK of a trace that has one: it is named with expected and got.
    log = root / "six/n7.log"
    lines = log.read_text().splitlines(keepends=True)
    pick_lines = [ln for ln in lines if "type=PICK" in ln]
    assert pick_lines
    dropped = pick_lines[0]
    log.write_text("".join(ln for ln in lines if ln != dropped))
    res = judge_run.judge_result(root, 1, 1)
    assert not res["ok"] and res["right"] == 7 and len(res["wrong"]) == 1
    bad = res["wrong"][0]
    assert bad["expected"] and bad["got"] == []
    assert judge_run.judge(root, 1, 1) == 1


def test_audit_layout_judges_only_traces_0_to_7(tmp_path: Path) -> None:
    root = _synthetic(tmp_path / "audit", layout="audit")
    res = judge_run.judge_result(root, 1, 1, layout="audit")
    assert res["ok"] and res["right"] == 8 and res["wrong"] == []
    # Run b has six stations playing traces 6,7,0,1,2,3; traces 0..3 there are not judged.
    assert res["trace_picks"][6] and res["trace_picks"][7]