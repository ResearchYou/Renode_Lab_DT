#!/usr/bin/env python3
"""The lab as it stands: one row per scenario and one per level, from the registry.

    scenario_table.py            # data/scenario_levels.csv and the two tables in results-scenarios.md
    scenario_table.py --check    # write nothing, exit 1 when the files are not what the registry gives

Everything comes from `results/registry.json`, which `factory/bin/registry` writes from the scenarios' commits and the
records of their flights, and from `scenario.yaml` at the commit the registry names. Rules:

- A level's row is about its image of record. *Wrong programs* are the rows of EXPECTED that fly at that level without
  the red team: *run* when a check of the emulated run refuses them, *host* when only the host suite does, *excused* when
  they survive and EXPECTED says why. Every one has a verdict on that image, or the row says how many have.
- *Red team* and *right programs* are the two other kinds of row, as EXPECTED marks them: programs that solve nothing and might
  still pass, and programs that differ from the reference and have to pass. An attack without the mark is a wrong program.
- *Margin* is the smallest distance of the reference from a limit, in percent of the limit, over the runs in `margins.json`.
  Limits on sensor noise are judged in standard deviations there and are left out here (UnderDeck).
- *Equal pairs* counts pairs of flights with equal seeds whose trusted logs are equal to the byte, of all such pairs.
- A persona round counts for a level by the gate's own rule (`scenario_gate.last_rounds`): flown on that image, or
  carried to it run by run.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results"
DATA = HERE.parent / "data" / "scenario_levels.csv"
DOC = HERE.parent / "results-scenarios.md"
BEGIN, END = "<!-- scenario tables: begin -->", "<!-- scenario tables: end -->"
FIELDS = ("scenario", "subject", "chips", "machines", "difficulty", "level", "image", "commit", "checks", "starter_passes", "typed_lines",
          "wrong", "wrong_judged", "by_run", "by_host", "excused", "red_team", "right", "reference_runs", "margin", "margin_check",
          "equal_pairs", "pairs", "round", "sessions", "passed", "first_run", "minutes", "sus")

sys.path.insert(0, str(HERE.parents[1] / "bin"))
import scenario_gate  # noqa: E402


def manifest(entry: dict[str, Any]) -> dict[str, Any]:
    import yaml

    text = subprocess.run(["git", "show", f"{entry['commit']}:scenario.yaml"], cwd=HERE, capture_output=True, text=True, check=True).stdout
    return yaml.safe_load(text)


def boards(hardware: list[Any]) -> tuple[str, int]:
    """(chips, how many machines with a processor) from scenario.yaml's lines; a number inside brackets repeats one outside."""
    lines = [item if isinstance(item, str) else " ".join(f"{key}: {value}" for key, value in item.items()) for item in hardware]
    text = "\n".join(lines)
    chips = [name for name in ("STM32F746", "STM32F4", "nRF52840") if re.search(name + r"(?!\d)" if name != "STM32F746" else name, text)]
    count = sum(int(number) for number in re.findall(r"\b(\d+)x\b", re.sub(r"\([^()]*\)", "", text)))
    return ", ".join(chips), count or 1


def rows_of(entry: dict[str, Any], about: dict[str, Any]) -> list[dict[str, Any]]:
    chips, machines = boards(about["hardware"])
    subject = str(about["title"]).partition(":")[2]
    checks = entry["manifest"]
    counts = entry["mutants"]["counts"]
    rounds = {}
    for found in scenario_gate.last_rounds(entry):
        carried = next((c for c in entry["carried"] if c["from"] == found["tag"] and c["to"] in entry["images"].values() and c["carried"]), None)
        rounds[carried["to"] if carried else found["tag"]] = found | (carried or {}).get("facts", {})
    lines = {str(size["level"]): size["typed"] for size in entry["size"]}
    rows = []
    for level, tag in entry["images"].items():
        kinds = Counter(counts.get("all", {})) + Counter(counts.get(level, {}))
        disk = next((d for d in entry["on_disk"] if d["tag"] == tag), None) or {"matrix": {}, "reference": {}, "repeats": {}}
        matrix = disk["matrix"]
        wrong = {"by_run": kinds["killed"] + kinds["sometimes"], "by_host": kinds["host_only"], "excused": kinds["survives"]}
        if matrix.get("expected") not in (None, sum(wrong.values())):
            raise SystemExit(f"scenario_table: {entry['title']} level {level}: {wrong} are not the {matrix['expected']} rows that flew")
        margins = [m for m in (entry["margins"]["doc"] or {}).get("margins", []) 
                   if str(m.get("level") or level) == level and m.get("margin") is not None and m.get("class") != "noise"]
        least = min(margins, key=lambda m: m["margin"], default=None)
        same, differ = len(disk["repeats"].get("same", [])), len(disk["repeats"].get("differ", []))
        seen = rounds.get(tag, {})
        baseline = checks["baseline"]
        rows.append({
            "scenario": entry["title"], "subject": subject.strip(), "chips": chips, "machines": machines, "difficulty": about["difficulty"],
            "level": level, "image": tag, "commit": str(disk.get("built_from") or "")[:8],
            "checks": len((checks.get("check_variants") or {}).get(f"checks_level{level}") or checks["checks"]),
            "starter_passes": len(baseline.get(level, []) if isinstance(baseline, dict) else baseline), "typed_lines": lines.get(level, ""),
            "wrong": sum(wrong.values()), "wrong_judged": matrix.get("judged", 0), **wrong,
            "red_team": (matrix.get("red_team") or {}).get("judged", 0), "right": len((matrix.get("solutions") or {}).get("passed", [])),
            "reference_runs": disk["reference"].get("passed", 0),
            "margin": "" if least is None else round(100 * least["margin"]), "margin_check": "" if least is None else least["check"],
            "equal_pairs": same, "pairs": same + differ,
            "round": seen.get("tag", ""), "sessions": seen.get("sessions", ""), "passed": seen.get("passed_in_budget", ""),
            "first_run": seen.get("first_run_passes", ""), "minutes": seen.get("median_minutes_at_pass") or "", "sus": seen.get("mean_sus") or ""})
    return rows


def to_csv(rows: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def tables(text: str) -> str:
    rows = list(csv.DictReader(io.StringIO(text)))
    by_name: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_name.setdefault(row["scenario"], []).append(row)

    def total(field: str) -> int:
        return sum(int(row[field] or 0) for row in rows)

    with_round = [row for row in rows if row["sessions"]]
    out = [f"{len(by_name)} scenarios with {len(rows)} levels. {total('wrong_judged')} wrong programs have a verdict on the images of record: "
           f"{total('by_run')} are refused by the emulated run, {total('by_host')} by the host suite alone, {total('excused')} pass and "
           f"are excused by name. {total('red_team')} red-team programs have a verdict too. {total('right')} right programs that are not the reference pass, "
           f"as did {total('reference_runs')} runs of the references. {total('equal_pairs')} of {total('pairs')} pairs of flights with equal seeds are equal to "
           f"the byte. {len(with_round)} levels have a persona round that counts: {total('sessions')} sessions, {total('passed')} "
           f"passed in their budget, {total('first_run')} at the first judged run.", "",
           "| Scenario | Subject | Chips | Machines | Difficulty | Levels | Lines to type, by level |", "|---|---|---|---:|---:|---:|---|"]
    for name, mine in by_name.items():
        first = mine[0]
        out.append(f"| {name} | {first['subject']} | {first['chips']} | {first['machines']} | {first['difficulty']} | {len(mine)} | "
                   f"{', '.join(row['typed_lines'] or '-' for row in mine)} |")
    out += ["", "| Level | Image | Checks (starter passes) | Wrong programs: run / host / excused | Red team | Right programs | Reference runs | "
            "Smallest margin | Equal pairs | Persona round: passed of sessions, first run | Minutes | SUS |",
            "|---|---|---:|---:|---:|---:|---:|---|---:|---|---:|---:|"]
    for row in rows:
        short = "" if row["wrong"] == row["wrong_judged"] else f" ({row['wrong_judged']} judged)"
        margin = f"{row['margin']} % `{row['margin_check']}`" if row["margin"] else "-"
        seen = f"{row['passed']} of {row['sessions']}, {row['first_run']}" if row["sessions"] else "open"
        out.append(f"| {row['scenario']} {row['level']} | `{row['image']}` | {row['checks']} ({row['starter_passes']}) | "
                   f"{row['by_run']} / {row['by_host']} / {row['excused']}{short} | {row['red_team']} | {row['right']} | {row['reference_runs']} | {margin} | "
                   f"{row['equal_pairs']} of {row['pairs']} | {seen} | {row['minutes'] or '-'} | {row['sus'] or '-'} |")
    return "\n".join(out)


def embed(doc: str, generated: str) -> str:
    head, begin, rest = doc.partition(BEGIN)
    _, end, tail = rest.partition(END)
    if not begin or not end:
        raise SystemExit(f"scenario_table: {BEGIN} ... {END} is missing in the document")
    return f"{head}{BEGIN}\n{generated}\n{END}{tail}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", type=Path, default=RESULTS / "registry.json")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--doc", type=Path, default=DOC)
    parser.add_argument("--check", action="store_true", help="write nothing, exit 1 when a file is out of date")
    args = parser.parse_args(argv)
    entries = json.loads(args.registry.read_text(encoding="utf-8"))["scenarios"]
    text = to_csv([row for entry in entries for row in rows_of(entry, manifest(entry))])
    doc = args.doc.read_text(encoding="utf-8")
    new = embed(doc, tables(text))
    if args.check:
        return int(new != doc or text != args.data.read_text(encoding="utf-8"))
    args.data.write_text(text, encoding="utf-8")
    args.doc.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
