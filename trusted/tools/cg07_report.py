#!/usr/bin/env python3
"""Assemble the cg07 measured tables from the cg06_flight summaries."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path.home() / "lab-scratch" / "cg07"
L1_CHECKS = ("run-completes", "two-clients", "mbap", "rtu-request", "bus-timing", "replies",
             "no-answer", "broken-reply", "own-answer")
L2_CHECKS = ("late-reply", "stalled-client", "reconnect", "queue", "broadcast", "bad-requests")
CHECKS = L1_CHECKS + L2_CHECKS


def rows(path: Path) -> dict:
    """The mutant rows of the level 2 section of trusted/mutations/EXPECTED."""
    out = {}
    level = None
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[level "):
            level = line[7:-1]
            continue
        if level != "2":
            continue
        name, _, rest = line.partition(":")
        if not rest.strip() or rest.strip().startswith("pass") or "class=red-team" in rest:
            continue
        d = {"name": name.strip()}
        for key in ("always", "sometimes"):
            m = re.search(rf"(?:^|\s){key}=(\S+)", rest)
            if m:
                d[key] = m.group(1)
        if d.get("always") in ("-", ""):
            d["always"] = "none"
        out[d["name"]] = d
    return out


def names(d: dict) -> set:
    v = d.get("always", "none")
    return set() if v in ("", "none") else set(v.split(","))


def main() -> int:
    exp = rows(ROOT / "trusted" / "mutations" / "EXPECTED")
    names_l2 = sorted(exp)
    print("## Level 1 seeds 1-200 (9 checks)\n")
    print("| gateway | passed all nine | failing checks (seeds failed/200) |")
    print("|---|---:|---|")
    l1q = json.loads((SCRATCH / "l1q4" / "flight_l1_gateway-l2_queue4" / "summary.json").read_text())
    print(f"| l2_queue4 | {l1q['passed']}/{l1q['total']} | "
          + (", ".join(f"{k} ({len(v)})" for k, v in sorted(l1q["failed_per_check"].items())) or "-") + " |")
    for n in names_l2:
        d = json.loads((SCRATCH / "l1" / f"flight_l1_{n}" / "summary.json").read_text())
        print(f"| {n} | {d['passed']}/{d['total']} | "
              + (", ".join(f"{k} ({len(v)})" for k, v in sorted(d["failed_per_check"].items())) or "-") + " |")
    print("\n## Level 2 seeds 1-1000 (15 checks)\n")
    hdr = " | ".join(CHECKS)
    print(f"| gateway | {hdr} | no END | passed all | prediction |")
    print("|---|" + "---:|" * (len(CHECKS) + 2) + "---|")
    for label, folder, key in [("l2_poll", "flight_l2_l2_poll", None),
                               ("l2_queue4", "flight_l2_l2_queue4", None)]:
        p = SCRATCH / folder / "summary.json"
        if p.is_file():
            d = json.loads(p.read_text())
            fails = d.get("failed_per_check", {})
            noend = sum(1 for v in d.get("per_seed", {}).values() if v.get("wrong"))
            print(f"| {label} | " + " | ".join(str(len(fails.get(c, []))) for c in CHECKS)
                  + f" | {noend} | {d['passed']}/{d['total']} | - |")
    for n in names_l2:
        p = SCRATCH / "l2" / f"flight_l2_{n}" / "summary.json"
        if not p.is_file():
            continue
        d = json.loads(p.read_text())
        fails = d.get("failed_per_check", {})
        noend = sum(1 for v in d.get("per_seed", {}).values() if v.get("wrong"))
        pred = names(exp[n])
        measured = {c for c in CHECKS if fails.get(c)}
        if d["passed"] > 0:
            verdict = f"SURVIVES {d['passed']} of 1000"
        elif measured - pred:
            verdict = "other check"
        elif measured != pred:
            verdict = "other check"
        else:
            verdict = "as predicted"
        print(f"| {n} | " + " | ".join(str(len(fails.get(c, []))) for c in CHECKS)
              + f" | {noend} | {d['passed']}/{d['total']} | {verdict} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())