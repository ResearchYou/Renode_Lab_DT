#!/usr/bin/env python3
"""Turn spike run logs into the numbers of Q2..Q5.

Every experiment reads the files ``gen_resc.py``/``run_spike.sh`` wrote under ``--results``:
``<name>/n*.log`` (USART2), ``<name>/console.log``, ``<name>/start.txt``/``end.txt`` (wall
clock), ``<name>/exit_code`` and ``<name>/n*.insn`` (executed instructions).

Usage::

    python3 analyze.py --results /tmp/q/results --out /tmp/q/results/summary.json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

MS2_PER_G = 9.801001
LSB_PER_G = 4096
LSB_UG = MS2_PER_G / LSB_PER_G * 1e6     # one LSB in micro-g: about 2393
# The driver runs the sensor in 12-bit low-power mode: values truncate toward zero to steps of
# 0.9765625 mg, which is 4 LSB of the 14-bit scale. Y carries the counter so that one counter
# step is exactly one of those steps and the counter wraps every 400 samples:
# Y = (k mod 400) * 4 mg. `lsb12` is the 12-bit value and lsb14 = 4 x lsb12.
COUNTER_LSB14 = 4.096                   # one counter step in 14-bit LSB
COUNTER_MOD = 400
TRUNC_STEP_UG = LSB_UG * 4              # 0.9765625 mg in micro-g
UG_PER_MG = 1000
PERIOD_US = 10_000
STEP_SAMPLE = 500
STEP_MG = 50
FIT_SKIP_US = 200_000                    # the shortest drift run a fit may start at
COST_SECONDS = 10
SCENARIO_MACHINES = 6
SCENARIO_SECONDS = 72

LINE_PATTERNS = {
    "boot": re.compile(r"^BOOT mode=(\d+) t=(\d+)$"),
    "all": re.compile(r"^A k=(\d+) t=(\d+) x=(-?\d+) y=(-?\d+) z=(-?\d+)$"),
    "count": re.compile(r"^C t=(\d+) n=(\d+) sx=(-?\d+) sy=(-?\d+) sz=(-?\d+)$"),
    "idle": re.compile(r"^I t=(\d+)$"),
    "ref": re.compile(r"^R seq=(\d+) t=(\d+)$"),
    "listen": re.compile(r"^L b=(\d+) t=(\d+)$"),
}
STARTED = re.compile(r"Machine started")
PAUSED = re.compile(r"Machine paused")
# Every firmware line carries micro-m/s^2; the pattern's expected values are micro-g.
# The firmware prints sensor_value_to_micro(), which is 1000x micro-m/s^2.
UMM_PER_UG = MS2_PER_G / 1000 * 1000 / 1000   # micro-m/s^2 per micro-g
# The quantisation step (4 LSB14) in micro-m/s^2: one printed value per 0.9765625 mg step.
TRUNC_STEP_UMM = TRUNC_STEP_UG * UMM_PER_UG


class AnalysisError(ValueError):
    """A log does not hold what the experiment should have produced."""


def parse_log(text: str) -> list[tuple[str, list[int]]]:
    """Return ``(kind, numbers)`` for every firmware line, BOOT first; other text is dropped."""
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        for kind, pattern in LINE_PATTERNS.items():
            match = pattern.match(line)
            if match:
                out.append((kind, [int(g) for g in match.groups()]))
                break
    return out


def boot_time(entries: list[tuple[str, list[int]]]) -> int:
    return next((n[1] for k, n in entries if k == "boot"), 1 << 62)


# ---- monitor output ----

TAG = re.compile(r"TAG(\d+)")
ERR_TAG = re.compile(r"ERR(\d+)\s*$")
# a command's own error, or the "Unknown command/property" a bad query prints
MONITOR_ERROR = re.compile(r"error executing command|Unknown (command|property)|Expected (\d+|one)", re.I)


def parse_monitor(console: str) -> dict[str, dict[str, str]]:
    """Split the console output into per-machine blocks.

    The generator writes ``TAG<i>`` before each machine's queries and ``ERR<i>`` before each
    query, both through ``log`` so they share the console logger. Keys are therefore ``0``,
    ``1``, ... in query order: except the first, each one follows an ``ERR<i>``. What follows
    directly is the answer; anything that looks like an error replaces it.
    """
    blocks: dict[str, dict[str, str]] = {}
    current = None
    key = ""
    for line in console.splitlines():
        tag = TAG.search(line)
        if tag:
            current = tag.group(1)
            blocks.setdefault(current, {})
            key = str(len(blocks[current]))
            blocks[current][key] = ""
            continue
        if current is None:
            continue
        if ERR_TAG.search(line):
            key = str(len(blocks[current]))
            blocks[current][key] = ""
            continue
        if MONITOR_ERROR.search(line):
            blocks[current][key] = (blocks[current][key] + " " + line.strip()).strip()[:200]
        elif blocks[current].get(key) or not blocks[current][key]:
            blocks[current][key] = (blocks[current][key] + " " + line.strip()).strip()[:200]
    return blocks


# ---- Q2 RESD ----

def sample_index(t_us: int, first_us: int) -> int:
    """The plan's sample number of a line: ``(t - t_first) / 10 ms``, rounded half up in integers."""
    return (t_us - first_us + PERIOD_US // 2) // PERIOD_US


def expected_ug(k: int, axis: int) -> int:
    """The pattern's value for sample ``k`` before quantisation (the file holds these)."""
    if axis == 0:
        return round(100 * math.sin(2 * math.pi * 1.0 * k / 100) * UG_PER_MG)
    if axis == 1:
        return (k % COUNTER_MOD) * 4 * UG_PER_MG
    return round((1000 + (STEP_MG if k >= STEP_SAMPLE else 0)) * UG_PER_MG)


def threshold_ug(ug: float) -> int:
    """What a stimulus of ``ug`` reads through the 12-bit mode, in micro-m/s^2.

    The printed value is lsb12 * 4 LSB14 = 4 * trunc(|ug| / 0.9765625 mg) * LSB.
    """
    return round(math.trunc((abs(ug) + 1e-6) / TRUNC_STEP_UG) * 4 * LSB_UG * UMM_PER_UG)


def quantized_match(read_umm: float, file_ug: int) -> tuple[bool, float]:
    """Is ``read_umm`` what the file value ``file_ug`` produces, and how far off is it in LSB."""
    return read_umm == threshold_ug(file_ug), (read_umm / UMM_PER_UG - file_ug) / LSB_UG


def analyze_const(logs: list[list[tuple[str, list[int]]]]) -> dict[str, Any]:
    """Do the read values equal the 1 g sample (500000, -250000, 1000000) ug after quantisation."""
    expected = [500_000, -250_000, 1_000_000]
    logs = sorted(logs, key=boot_time)
    out: dict[str, Any] = {
        "boot_mode": logs[0][0][1] if logs[0] else None,
        "n_samples": [sum(1 for k, _ in entries if k == "all") for entries in logs],
    }
    samples = [n for k, n in logs[0] if k == "all"]
    if not samples:
        out.update({"exact_after_quantisation": False, "note": "no A line in the first log"})
        return out
    ok = [quantized_match(read, e) for read, e in zip(samples[0][2:5], expected)]
    out.update({"read_umm_first": samples[0][2:5], "expected_umm": [threshold_ug(e) for e in expected],
                "exact_after_quantisation": all(o for o, _ in ok),
                "worst_lsb": round(max(abs(err) for _, err in ok), 2),
                "all_samples_exact": all(quantized_match(r, e)[0] for n in samples
                                         for r, e in zip(n[2:5], expected))})
    return out


def kn(k: int) -> int:
    """The counter value Y shows for sample ``k``: k modulo the 400-sample wrap."""
    return k % COUNTER_MOD


def k_of(y_umm: float, prev: int | None) -> int:
    """Unwrap the counter: the smallest sample after ``prev`` whose counter value is ``y_umm``."""
    value = round(y_umm / UMM_PER_UG / (COUNTER_LSB14 * UG_PER_MG))
    if not 0 <= value < COUNTER_MOD:
        raise AnalysisError(f"counter value {value} outside 0..{COUNTER_MOD - 1}")
    if prev is None:
        return value
    return prev + 1 + (value - kn(prev + 1)) % COUNTER_MOD


def analyze_pattern(logs_by_machine: dict[str, list[tuple[str, list[int]]]]) -> dict[str, Any]:
    """Values against the pattern file, the k sequence, and t - k * 10 ms."""
    out: dict[str, Any] = {}
    for name, entries in logs_by_machine.items():
        samples = [n for k, n in entries if k == "all"]
        res: dict[str, Any] = {"boot": [n for k, n in entries if k == "boot"][:1], "n_samples": len(samples)}
        out[name] = res
        if not samples:
            continue
        ks: list[int] = []
        for n in samples:
            try:
                ks.append(k_of(n[3], ks[-1] if ks else None))
            except AnalysisError as exc:
                res["counter_error"] = str(exc)
                break
        if len(ks) != len(samples):
            continue
        repeat = [(i, k) for i, k in enumerate(ks) if i and k == ks[i - 1]]
        res.update({"k_first": ks[0], "k_last": ks[-1], "n_repeats": len(repeat), "repeats": repeat[:20]})
        # a repeat is still in order; a counter that stands still is reported under repeats only
        skips = [(i, ks[i - 1], k) for i, k in enumerate(ks) if i and k > ks[i - 1] + 1]
        res.update({"skips": skips[:20], "n_skips": len(skips)})
        verdict = {axis: [quantized_match(n[2 + i], expected_ug(k, i)) for n, k in zip(samples, ks)]
                   for i, axis in enumerate("xyz")}
        for axis, pairs in verdict.items():
            misses = [(k, round(err, 2)) for (ok, err), k in zip(pairs, ks) if not ok]
            res[f"axis_{axis}"] = {"n_mismatch": len(misses), "worst_lsb": round(max(
                (abs(err) for _, err in pairs), default=0.0), 2), "first_mismatches": misses[:10]}
        res["xyz_exact"] = all(v["n_mismatch"] == 0 for a, v in res.items() if a.startswith("axis_"))
        res["in_order_unique"] = not repeat and not skips
        res["offset_us"] = offset_stats([n[1] - k * PERIOD_US for n, k in zip(samples, ks)])
        res["after_file"] = summarize_after([n for k, n in zip(ks, samples) if k > 999])
    out["all_k_once_in_order"] = all(r.get("in_order_unique") for r in out.values()) if out else False
    out["xyz_exact"] = all(r.get("xyz_exact") for r in out.values()) if out else False
    return out


def summarize_after(samples: list[list[int]]) -> dict[str, Any]:
    """What is left on the lines in the second after the last file sample."""
    if not samples:
        return {"n": 0}
    unique_z = sorted({n[4] for n in samples})
    return {"n": len(samples), "unique_z_read": unique_z[:4],
            "z_matches_last_file_sample": unique_z == sorted({threshold_ug(expected_ug(999, 2))}),
            "y_is_last_counter": all(round(n[3] / UMM_PER_UG / (COUNTER_LSB14 * UG_PER_MG)) == kn(999)
                                     for n in samples)}


def offset_stats(offsets: list[int]) -> dict[str, float]:
    if not offsets:
        return {"mean_us": 0.0, "min_us": 0.0, "max_us": 0.0}
    return {"mean_us": round(sum(offsets) / len(offsets), 1), "min_us": min(offsets), "max_us": max(offsets)}


# ---- Q3 drift and Q4 late boot ----

def pair_sequences(ref: list[tuple[int, int]], listen: list[tuple[int, int]]) -> tuple[list[tuple[int, int, int]], int]:
    """Pair each receive with the next reference byte of the same value, in order.

    Returns the pairs ``(ref_t, listen_t, seq)`` and how many receives found no later byte.
    """
    pairs = []
    unmatched = 0
    cursor = 0
    for byte, listen_t in listen:
        match = next((i for i in range(cursor, len(ref)) if ref[i][1] == byte), None)
        if match is None:
            unmatched += 1
            continue
        pairs.append((ref[match][0], listen_t, (match + unmatched)))
        cursor = match + 1
    return pairs, unmatched


def fit_pm(pairs: list[tuple[int, int, int]]) -> dict[str, Any]:
    """Least-squares fit listen_t = a + b * ref_t; ppm = (b - 1) 1e6 plus the RMS residual."""
def fit_pm(pairs: list[tuple[int, int]]) -> dict[str, Any]:
    n = len(pairs)
    if n < 8 or len({p[0] for p in pairs}) < 2:
        return {"n": n, "ppm": None, "rms_residual_us": None}
    mx = sum(p[0] for p in pairs) / n
    my = sum(p[1] for p in pairs) / n
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    b = sum((p[0] - mx) * (p[1] - my) for p in pairs) / sxx
    a = my - b * mx
    residuals = [p[1] - a - b * p[0] for p in pairs]
    return {"n": n, "ppm": round((b - 1) * 1e6, 2),
            "rms_residual_us": round(math.sqrt(sum(r * r for r in residuals) / n), 2)}


def analyze_clock(logs_by_machine: dict[str, list[tuple[str, list[int]]]], nominal_ppm: dict[str, float] | None = None,
                  window_us: int = 55_000_000) -> dict[str, Any]:
    """Drift of every listener against the reference machine (the one that logs ``R``)."""
    nominal_ppm = nominal_ppm or {}
    out: dict[str, Any] = {"machines": {}, "listeners": []}
    ref_name = next((n for n, e in logs_by_machine.items() if any(k == "ref" for k, _ in e)), None)
    ref = [n for k, n in logs_by_machine.get(ref_name or "", []) if k == "ref"]
    for name, entries in logs_by_machine.items():
        ref_lines = [n for k, n in entries if k == "ref"]
        listen = [(n[0], n[1]) for k, n in entries if k == "listen"]
        info: dict[str, Any] = {"boot": [n for k, n in entries if k == "boot"][:1], "n_ref": len(ref_lines),
                                "n_listen": len(listen)}
        out["machines"][name] = info
        if name == ref_name:
            out["reference"] = name
            info["first_t"] = ref_lines[0][1] if ref_lines else None
            info["last_t"] = ref_lines[-1][1] if ref_lines else None
            continue
        out["listeners"].append(name)
        if not listen:
            continue
        pairs: list[tuple[int, int, int]]
        if ref:
            pairs, unmatched = pair_sequences(ref, listen)
            info["first_10"] = listen[:10]
            earlier = [t for t, _ in ref if t < listen[0][1]]
            info["first_byte_true_time_s"] = round(earlier[-1] / 1e6, 4) if earlier else None
            info["boot_true_time_s"] = info["boot"][0][1] / 1e6 if info["boot"] else None
            info["latency_us"] = round(listen[0][1] - info["first_byte_true_time_s"] * 1e6, 1) if earlier else None
            last_true = ref[-1][0]
            info["received_after_ref_stopped"] = sum(1 for _, t in listen if t > last_true)
            info["first_byte_expected"] = next((seq for t, seq in ref if info["boot"] and t >= info["boot"][0][1]),
                                               None) if info["boot"] else None
            info["clean_start"] = info["first_byte_expected"] == listen[0][0]
            info["clean_sequence"] = bool(pairs) and all(
                p[2] == listen[0][0] + i for i, p in enumerate(pairs))
        else:
            pairs = [(i * PERIOD_US, t, i) for i, (_, t) in enumerate(listen)]
            info["note"] = "no reference in this run"
        out.setdefault("fits", {})[name] = {
            "all": fit_pm(pairs),
            "after_window": fit_pm([p for p in pairs if p[0] >= window_us])}
        if name in nominal_ppm:
            out.setdefault("nominal_ppm", {})[name] = nominal_ppm[name]
    return out


# ---- Q5 cost ----

def analyze_cost_row(name: str, run_dir: Path) -> dict[str, Any]:
    wall = wall_seconds(run_dir)
    machines: dict[str, Any] = {}
    for log in sorted(run_dir.glob("n*.log")):
        entries = parse_log(log.read_text(errors="replace"))
        machines[log.stem] = {
            "boot": [n for k, n in entries if k == "boot"][:1],
            "n_lines": len(entries),
            "first_samples": [n for k, n in entries if k == "all"][:2],
            "counts": [n for k, n in entries if k == "count"][:2],
            "first_idle": [n for k, n in entries if k == "idle"][:1],
        }
    insn = {p.stem: p.read_text(errors="replace").strip()[:160] for p in sorted(run_dir.glob("n*.insn"))}
    console = (run_dir / "console.log").read_text(errors="replace") if (run_dir / "console.log").exists() else ""
    return {"name": name, "exit_code": exit_code(run_dir), "wall_s": wall,
            "wall_per_virtual_s": round(wall / COST_SECONDS, 2) if wall else None,
            "machine_started_to_paused_s": machine_timings(console),
            "instructions_available": any(v.startswith("Executed") for v in insn.values()),
            "instructions_text": insn, "machines": machines}


def wall_seconds(run_dir: Path) -> float | None:
    try:
        return round(float((run_dir / "end.txt").read_text()) - float((run_dir / "start.txt").read_text()), 2)
    except (OSError, ValueError):
        return None


def exit_code(run_dir: Path) -> int | None:
    try:
        return int((run_dir / "exit_code").read_text())
    except (OSError, ValueError):
        return None


def machine_timings(console: str) -> float | None:
    started = paused = None
    for line in console.splitlines():
        stamp = clock_seconds(line)
        if stamp is None:
            continue
        if started is None and STARTED.search(line):
            started = stamp
        if PAUSED.search(line):
            paused = stamp
    return round(paused - started, 3) if started is not None and paused is not None else None


def clock_seconds(line: str) -> float | None:
    match = re.match(r"^(\d+):(\d+):(\d+)\.(\d+)", line)
    if match is None:
        return None
    h, m, s, frac = match.groups()
    return int(h) * 3600 + int(m) * 60 + int(s) + int(frac) / 10 ** len(frac)


# ---- determinism ----

def compare_runs(runs: list[Path]) -> dict[str, Any]:
    """Are the USART2 logs identical across the runs of the same setup?"""
    latest = sorted(runs)[-1]
    out: dict[str, Any] = {"runs": [r.name for r in runs], "identical": {}}
    for log in sorted(latest.glob("n*.log")):
        bodies = [(r / log.name).read_bytes() if (r / log.name).exists() else b"" for r in runs]
        match = [b for b in bodies if b == bodies[0]]
        out["identical"][log.stem] = len(match) == len(bodies)
        other = next((b for b in bodies if b != bodies[0]), None)
        if other is not None:
            out.setdefault("first_difference", {})[log.stem] = first_difference(bodies[0], other)
    out["all_identical"] = all(out["identical"].values())
    return out


def first_difference(a: bytes, b: bytes) -> int:
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


# ---- summary ----

def gather(results: Path) -> dict[str, Any]:
    summary: dict[str, Any] = {"resd": {}, "pattern": {}, "drift": {}, "lateboot": {}, "cost": {}, "determinism": {}}
    const_logs = [parse_log(p.read_text(errors="replace")) for p in sorted((results / "const").glob("n*.log"))]
    summary["resd"] = analyze_const(const_logs) if const_logs else {"status": "not run"}
    if (results / "pattern").is_dir():
        summary["pattern"] = analyze_pattern(
            {p.stem: parse_log(p.read_text(errors="replace")) for p in sorted((results / "pattern").glob("n*.log"))})
    if (results / "drift").is_dir():
        summary["drift"] = analyze_clock(read_logs(results / "drift"), {"n1": 180, "n2": -90})
    if (results / "lateboot").is_dir():
        summary["lateboot"] = analyze_clock(read_logs(results / "lateboot"), {"n1": 180})
        summary["lateboot"]["method"] = "cpu IsHalted true before the first RunFor, IsHalted false after 1.2 s"
    for run_dir in sorted(results.glob("cost-?")):
        summary["cost"][run_dir.name] = analyze_cost_row(run_dir.name, run_dir)
    det = sorted(results.glob("det-f*"))
    if det:
        summary["determinism"] = compare_runs(det)
    summary["scenario_estimate"] = estimate(summary["cost"])
    return summary


def read_logs(run_dir: Path) -> dict[str, list[tuple[str, list[int]]]]:
    return {p.stem: parse_log(p.read_text(errors="replace")) for p in sorted(run_dir.glob("n*.log"))}


def estimate(cost: dict[str, Any]) -> dict[str, Any]:
    """Extrapolate the cheapest working row to the scenario's 6 sensor machines and 72 s."""
    for row in ("c", "d", "e", "b"):
        info = cost.get(f"cost-{row}") or {}
        per_s = info.get("wall_per_virtual_s")
        machines = len(info.get("machines") or {})
        if per_s and machines:
            return {"row": f"cost-{row}", "wall_per_virtual_s": per_s,
                    "wall_6sensors_72s_h": round(per_s / machines * SCENARIO_MACHINES * SCENARIO_SECONDS / 3600, 2)}
    return {"note": "no usable cost row"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(gather(args.results), indent=1) + "\n", encoding="utf-8")
    console = (args.results / "console.log")
    if console.exists():
        (args.results / "monitor.json").write_text(json.dumps(parse_monitor(console.read_text(errors="replace")),
                                                             indent=1) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())