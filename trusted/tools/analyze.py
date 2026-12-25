#!/usr/bin/env python3
"""Read the logs of one CarpatSat run and report the cs02 goal checks c, d, e and f.

    analyze.py c OUT          bus.log true SoC vs the twin on the logged 0x200 frames
    analyze.py d OUT          every level-1 T event at its planned time +-5 ms
    analyze.py e OUT1 OUT2    bus.log and radio.log identical between two runs
    analyze.py f OUT          both power cuts, no CAN error frame, wall and peak memory
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "trusted" / "model",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from cs_plan import draw  # noqa: E402
from cs_twin import fly, report_times  # noqa: E402

LINE_T = re.compile(r"^(\d+)\s+(.*)$")


def read_lines(path: Path) -> list[str]:
    return path.read_text(errors="replace").splitlines()


def parse_t(line: str):
    m = LINE_T.match(line)
    if m:
        return int(m.group(1)), m.group(2)
    return None


def load_plan(out: Path):
    meta_path = out / "meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text())
        return draw(meta["seed"], meta["level"]), meta
    plan_path = out / "plan.json"
    if plan_path.is_file():
        p = json.loads(plan_path.read_text())
        return draw(p["seed"], p["level"]), p
    raise SystemExit(f"no meta.json or plan.json in {out}")


def check_c(out: Path) -> bool:
    plan, meta = load_plan(out)
    bus = read_lines(out / "bus.log")
    eps = []
    frames = []
    for line in bus:
        m = re.match(r"^(\d+) EPS id=0x100 soc_mp=(-?\d+)", line)
        if m:
            eps.append((int(m.group(1)), int(m.group(2)) / 1000.0))
            continue
        m = re.match(r"^(\d+) RX id=0x200 dlc=8 data=([0-9a-fA-F]{16})", line)
        if m:
            data = bytes.fromhex(m.group(2))
            frames.append({"t_ms": int(m.group(1)), "bits": data[0] & 7, "after_reports": len(eps)})
    rows = fly(plan, frames, report_ms=[t for t, _ in eps])
    planned = len(report_times(plan))
    n = min(len(eps), len(rows))
    worst, worst_t = 0.0, 0
    over = 0
    for k in range(n):
        d = abs(eps[k][1] - rows[k].soc)
        if d > worst:
            worst, worst_t = d, eps[k][0]
        if d > 0.5:
            over += 1
    print(f"c: reports logged={len(eps)} planned={planned} compared={n} "
          f"frames_received={len(frames)} worst_diff={worst:.3f} at_t_ms={worst_t} over_0.5={over}")
    return over == 0 and n > 0 and len(eps) == planned


def find_evt(lines: list[str], name: str):
    out = []
    for line in lines:
        m = re.match(r"^(\d+) EVT name=([a-z0-9_]+)", line)
        if m and m.group(2) == name:
            out.append(int(m.group(1)))
    return out


def check_d(out: Path) -> bool:
    plan, meta = load_plan(out)
    bus = read_lines(out / "bus.log")
    radio = read_lines(out / "radio.log")
    end = plan.end_ms
    ok = True
    print("d: row/name planned_ms logged_ms diff_ms source")
    cmds_logged = {}
    for line in radio:
        m = re.match(r"^(\d+) CMD n=(\d+) ", line)
        if m:
            cmds_logged.setdefault(int(m.group(2)), []).append(int(m.group(1)))
    boot_bus = None
    boot_radio = None
    for line in bus:
        m = re.match(r"^(\d+) BOOT ", line)
        if m:
            boot_bus = int(m.group(1))
            break
    for line in radio:
        m = re.match(r"^(\d+) BOOT ", line)
        if m:
            boot_radio = int(m.group(1))
            break
    for e in plan.events:
        if e.kind != "T" or e.t_ms > end:
            continue
        logged, source = None, "?"
        if e.name == "power_on":
            candidates = [v for v in (boot_bus, boot_radio) if v is not None]
            if candidates:
                logged, source = min(candidates, key=lambda v: abs(v - e.t_ms)), "BOOT"
        elif e.cmd >= 0:
            cands = cmds_logged.get(e.cmd, [])
            if cands:
                logged, source = min(cands, key=lambda v: abs(v - e.t_ms)), "CMD"
        else:
            ev = find_evt(bus, e.name)
            if ev:
                logged, source = min(ev, key=lambda v: abs(v - e.t_ms)), "EVT"
        diff = None if logged is None else logged - e.t_ms
        good = diff is not None and abs(diff) <= 5
        ok = ok and good
        print(f"d: {e.row}/{e.name} {e.t_ms} {logged} {diff} {source} {'ok' if good else 'FAIL'}")
    return ok


def check_e(out1: Path, out2: Path) -> bool:
    ok = True
    for name in ("bus.log", "radio.log"):
        a, b = (out1 / name).read_bytes(), (out2 / name).read_bytes()
        same = a == b
        ok = ok and same
        print(f"e: diff {name}: {'identical' if same else 'DIFFERENT'} ({len(a)} vs {len(b)} bytes)")
    return ok


ERROR_RE = re.compile(r"(TXERR|CANERR|RXERR|ERROR|EXCEPTION|Exception|Traceback)")


def check_f(out: Path, metrics: Path | None) -> bool:
    driver = read_lines(out / "driver.log") if (out / "driver.log").is_file() else []
    holds = {1: False, 2: False}
    releases = {1: False, 2: False}
    for line in driver:
        m = re.match(r"^HOLD idx=(\d+) ", line)
        if m:
            holds[int(m.group(1))] = True
        m = re.match(r"^RELEASE idx=(\d+) ", line)
        if not m:
            m = re.search(r"RELEASE .* idx=(\d+)", line)
        if m:
            releases[int(m.group(1))] = True
    print(f"f: hold lines 1={holds[1]} 2={holds[2]} release lines 1={releases[1]} 2={releases[2]}")
    ok = all(holds.values()) and all(releases.values())
    for node in ("bus", "radio"):
        lines = read_lines(out / f"{node}.log")
        bad = [ln for ln in lines if ERROR_RE.search(ln)]
        end = [ln for ln in lines if re.match(r"^\d+ END ", ln)]
        print(f"f: {node} error_lines={len(bad)} end={end[-1] if end else None}")
        if bad:
            print("   first:", bad[0])
        ok = ok and not bad and bool(end)
        if end:
            m = re.search(r"txerr=(\d+) rx_bad=(\d+)", end[-1])
            if m:
                ok = ok and m.group(1) == "0" and m.group(2) == "0"
    run_json = out / "run.json"
    if run_json.is_file():
        rj = json.loads(run_json.read_text())
        wall = rj.get("wall_seconds")
        cpu = rj.get("cpu_seconds")
        print(f"f: renode_wall_s={wall} cpu_s={cpu} exit={rj.get('exit_code')} "
              f"end_reached={rj.get('end_reached')}")
        ok = ok and rj.get("end_reached") is True
    if metrics is not None and metrics.is_file():
        mj = json.loads(metrics.read_text())
        peak = mj.get("memory_peak_bytes")
        print(f"f: metrics wall_seconds={mj.get('wall_seconds')} "
              f"memory_peak_bytes={peak} ({None if peak is None else round(peak / 2**30, 3)} GiB) "
              f"status={mj.get('status')} exit_code={mj.get('exit_code')}")
        ok = ok and peak is not None and peak < int(1.5 * 2**30)
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="cs02 log analysis")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("c", "d"):
        p = sub.add_parser(name)
        p.add_argument("out", type=Path)
    p = sub.add_parser("e")
    p.add_argument("out1", type=Path)
    p.add_argument("out2", type=Path)
    p = sub.add_parser("f")
    p.add_argument("out", type=Path)
    p.add_argument("--metrics", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "c":
        ok = check_c(args.out)
    elif args.cmd == "d":
        ok = check_d(args.out)
    elif args.cmd == "e":
        ok = check_e(args.out1, args.out2)
    else:
        ok = check_f(args.out, args.metrics)
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
