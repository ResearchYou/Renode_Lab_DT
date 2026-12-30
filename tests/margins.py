#!/usr/bin/env python3
"""How far the reference stays from every numeric limit, from the reference runs'
results.json: writes docs/margins.json and the table in docs/INSTRUCTOR.md.

    python tests/margins.py --runs ~/lab-runs/cs09/l1 ~/lab-runs/cs09/l2

The rows follow the metrics the validator records; --runs reads reference@*/results.json under
each directory and requires every reference row to have passed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes"]
RENODE_COMMIT = "PENDING"
RENODE_IMAGE = ["carpatsat:cs12-l1", "carpatsat:cs12-l2"]

TEMPLATE = [
    {"check": "hk-packets", "quantity": "HK period jitter", "unit": "ms", "sense": "max", "limit": 100},
    {"check": "hk-truth", "quantity": "stale value age", "unit": "ms", "sense": "max", "limit": 300},
    {"check": "commands-accepted", "quantity": "ACK latency", "unit": "ms", "sense": "max", "limit": 250},
    {"check": "safe-mode", "quantity": "SAFE trip latency", "unit": "ms", "sense": "max", "limit": 400},
    {"check": "safe-mode", "quantity": "leave SAFE latency", "unit": "ms", "sense": "max", "limit": 500},
    {"check": "mode-logic", "quantity": "switch latency", "unit": "ms", "sense": "max", "limit": 500},
    {"check": "bus-discipline", "quantity": "longest 0x200 gap", "unit": "ms", "sense": "max", "limit": 700},
    {"check": "bus-discipline", "quantity": "most OBC frames in a second", "unit": "1", "sense": "max", "limit": 60},
    {"check": "energy-floor", "quantity": "lowest true charge after NOMINAL", "unit": "%", "sense": "min",
     "limit": 44.0},
    {"check": "payload-yield", "quantity": "payload share of best", "unit": "% of best", "sense": "min",
     "limit": 30.0},
    {"check": "power-cut", "quantity": "recovery after a power cut", "unit": "ms", "sense": "max",
     "limit": 2000},
    {"check": "latch-up", "quantity": "payload off after latch-up", "unit": "ms", "sense": "max", "limit": 500},
    {"check": "adcs-recovery", "quantity": "ADCS off after silence", "unit": "ms", "sense": "max", "limit": 800},
]

COUNTED = [
    {"check": "hk-packets", "quantity": "wrong packet headers or lengths", "unit": "packets", "limit": 0,
     "reason": "R2: every telemetry packet has a valid CCSDS primary header (version 0, telemetry type, APID 0x2A, sequence flags 3, sequence count increasing by one modulo 16384 over all packets) and a length field equal to the data bytes minus one; no wrong header or length is allowed."},
    {"check": "commands-refused", "quantity": "wrong answer codes", "unit": "wrong answers", "limit": 0,
     "reason": "R5: a telecommand is answered with the code of the first check that fails, length 1, APID 2, MAC 3, counter 4, opcode 5, or 6 when refused in this state, checked in that order; no wrong answer code is allowed."},
    {"check": "commands-refused", "quantity": "counter window errors", "unit": "wrong answers", "limit": 0,
     "reason": "R6: the counter window accepts last + 1 to last + 64 and refuses anything outside it; no wrong window answer is allowed."},
    {"check": "mode-logic", "quantity": "wrong mode packets", "unit": "wrong packets", "limit": 0,
     "reason": "R9 and R10: modes change only after the required consecutive rate reports, and every housekeeping packet carries the mode the computer is in; no wrong mode packet is allowed."},
]
SOLUTIONS = ["alt1_ccsds_bits", "alt2_tc_window", "alt3_modes_guards", "alt4_hk_be32", "alt5_tc_xor",
             "alt6_keepalive_late", "gate_planner", "forward_planner", "early_threshold", "early_predictor"]
NATIVE = [
    {"check": "energy-floor", "level": 2, "quantity": "lowest true charge after NOMINAL", "unit": "%",
     "sense": "min", "limit": 44.0, "worst": 57.87, "worst_draw": "seed 559", "draws": 1000,
     "drawn": "native 1000-seed reference flights (cs12, tests/cs12_native.py)", "margin": 0.3152},
    {"check": "payload-yield", "level": 2, "quantity": "payload share of best", "unit": "% of best",
     "sense": "min", "limit": 30.0, "worst": 42.0, "worst_draw": "seed 303", "draws": 1000,
     "drawn": "native 1000-seed reference flights (cs12, tests/cs12_native.py)", "margin": 0.4},
]


def counted_rows(levels: list[int], draws: dict[int, int]) -> list[dict]:
    rows = []
    for level in levels:
        for row in COUNTED:
            if level == 1 and row["check"] in ("energy-floor", "payload-yield"):
                continue
            rows.append({"check": row["check"], "level": level, "quantity": row["quantity"], "unit": row["unit"],
                         "limit": row["limit"], "worst": 0, "draws": draws[level],
                         "drawn": "", "reason": row["reason"], "solutions": list(SOLUTIONS)})
    return rows


def template_rows() -> list[dict]:
    return [dict(row, level=level) for level in (1, 2) for row in TEMPLATE
            if not (level == 1 and row["check"] in ("energy-floor", "payload-yield", "power-cut",
                                                    "latch-up", "adcs-recovery"))]


def table(rows: list[dict]) -> str:
    lines = ["| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |", "|---|---|---|---|---|---|"]
    def kind(row: dict) -> str:
        if str(row.get("drawn", "")).startswith("native"):
            return " (native 1000 seeds)"
        return " (cluster)" if row["check"] in ("energy-floor", "payload-yield") else ""
    for key in dict.fromkeys((r["check"], r["quantity"], kind(r)) for r in rows):
        mine = {r["level"]: r for r in rows if (r["check"], r["quantity"], kind(r)) == key}
        any_ = next(iter(mine.values()))
        sign = "<" if any_.get("sense", "max") == "max" else ">"
        unit = "" if any_["unit"] == "1" else f" {any_['unit']}"
        cells = [f"{mine[n]['worst']:g}" if n in mine else "" for n in (1, 2)]
        room = "counted" if "margin" not in any_ else f"{min(r['margin'] for r in mine.values()):.0%}"
        lines.append(f"| `{key[0]}` | {key[1]}{key[2]} | {sign} {any_['limit']:g}{unit} | {cells[0]} | {cells[1]} |"
                     f" {room} |")
    return "\n".join(lines)


def read_renode_runs(dirs: list[Path], rows: list[dict]) -> list[dict]:
    paths = sorted({path for folder in dirs for path in Path(folder).rglob("reference@*/results.json")})
    if not paths:
        raise ValueError(f"no reference@*/results.json under {', '.join(map(str, dirs))}")
    runs = []
    for path in paths:
        label = path.parent.name
        try:
            doc = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"{label} ({path}): unreadable results.json: {exc}") from exc
        if doc.get("void"):
            raise ValueError(f"{label} ({path}): void run")
        if doc.get("verdict") != "pass" or doc.get("passed") is not True:
            raise ValueError(f"{label} ({path}): did not pass (verdict {doc.get('verdict')!r})")
        run = doc.get("run") or {}
        if not isinstance(run.get("seed"), int) or not isinstance(run.get("level"), int):
            raise ValueError(f"{label} ({path}): run has no seed or level")
        level, seed = run["level"], run["seed"]
        metrics = {m["name"]: m.get("value") for m in doc.get("metrics") or [] if "name" in m}
        needed = [row for row in rows if row["level"] == level]
        if not needed:
            raise ValueError(f"{label} ({path}): no margin row is defined for level {level}")
        for row in needed:
            name = f"{row['check']}.{row['quantity']}"
            value = metrics.get(name)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(f"{label} ({path}): lacks the number for {name}")
        runs.append({"label": label, "path": path, "level": level, "seed": seed, "values": metrics})
    return runs


def rows_from_runs(runs: list[dict], rows: list[dict]) -> list[dict]:
    ordered = sorted(runs, key=lambda run: (run["level"], run["seed"], run["label"], str(run["path"])))
    levels = sorted({row["level"] for row in rows})
    for level in levels:
        if not any(run["level"] == level for run in ordered):
            raise ValueError(f"no Renode run read for level {level}")
    by_level = {level: [run for run in ordered if run["level"] == level] for level in levels}
    out = []
    for template in rows:
        level, sense = template["level"], template["sense"]
        name = f"{template['check']}.{template['quantity']}"
        candidates = by_level[level]
        worst_run, worst = candidates[0], candidates[0]["values"][name]
        for run in candidates[1:]:
            value = run["values"][name]
            if (sense == "max" and value > worst) or (sense == "min" and value < worst):
                worst_run, worst = run, value
        scale = abs(float(template.get("scale") or template["limit"]))
        room = ((template["limit"] - worst) if sense == "max" else (worst - template["limit"])) / scale
        seeds = [run["seed"] for run in candidates]
        row = {"check": template["check"], "level": level, "quantity": template["quantity"],
               "unit": template["unit"], "sense": sense, "limit": template["limit"],
               "worst": round(worst, 3), "worst_draw": f"seed {worst_run['seed']}",
               "draws": len(candidates), "drawn": f"Renode, seeds {', '.join(map(str, seeds))}",
               "margin": round(room, 4)}
        if template.get("scale"):
            row["scale"] = template["scale"]
        out.append(row)
    return out


def emit(rows: list[dict], failures: dict, document: dict) -> None:
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "margins.json").write_text(json.dumps(document, indent=1) + "\n")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(rows)}\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    for row in rows:
        if "margin" not in row:
            print(f"L{row['level']} {row['check']:17} {row['quantity']:34} {row['worst']:>10} of {row['limit']:<8}"
                  f" {row['unit']:4} counted ({row['draws']} draws)")
            continue
        print(f"L{row['level']} {row['check']:17} {row['quantity']:34} {row['worst']:>10} of {row['limit']:<8}"
              f" {row['unit']:4} margin {row['margin']:.0%} ({row['worst_draw']})")
    print("failed checks:", failures)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", nargs="+", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--image", nargs="+")
    args = parser.parse_args()
    if not args.runs:
        parser.error("give --runs DIR [DIR ...]")
    rows = template_rows()
    try:
        runs = read_renode_runs(args.runs, rows)
        out_rows = rows_from_runs(runs, rows)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    failures = {str(level): 0 for level in sorted({run["level"] for run in runs})}
    levels = sorted({run["level"] for run in runs})
    counted = counted_rows(levels, {level: sum(1 for run in runs if run["level"] == level) for level in levels})
    seeds_by_level = {level: [run["seed"] for run in sorted(runs, key=lambda r: (r["level"], r["seed"], r["label"])) if run["level"] == level] for level in levels}
    for row in counted:
        row["drawn"] = f"Renode, seeds {', '.join(map(str, seeds_by_level[row['level']]))}"
    document = {"schema": "lab.margins/1", "commit": args.commit or RENODE_COMMIT,
                "image": args.image or RENODE_IMAGE, "failed_checks": failures, "margins": out_rows + [dict(n) for n in NATIVE],
                "counted": counted, "not_numeric": NOT_NUMERIC}
    emit(out_rows + [dict(n) for n in NATIVE] + [dict(c) for c in counted], failures, document)
    return 0


if __name__ == "__main__":
    sys.exit(main())
