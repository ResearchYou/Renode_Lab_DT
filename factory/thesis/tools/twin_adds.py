#!/usr/bin/env python3
"""What the emulated run finds that the host cannot: every judged run of the persona rounds, by what refused it.

    twin_adds.py collect [--sessions DIR]   # data/judged_runs.csv from the graders' results.json (only on the lab host)
    twin_adds.py [--check]                  # the table in results-personas.md from that CSV

Rules:

- A run counts when it gave the participant a verdict; runs lost to the platform, void and automatic final runs do not.
- A refused run is *host* when the build failed or the scenario's host suite did (the graders skip the emulation
  then, so the run might have been refused there too). It is *twin* when the firmware built, its
  host suite was green, and only checks of the emulated run failed. Scenarios without a host suite have no such split:
  every refusal there but a failed build is the twin's, and the table keeps them apart.
- "After a green local check" means that the last local check before the run, which is the sample of the host suite the
  participant has, had passed.
- Red-team sessions are left out: they look for holes, they do not solve the task.
- Sessions whose results.json is gone (the rounds before the loss of December) are counted in `collect`'s last line only.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

from persona_table import counted

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results"
DATA = HERE.parent / "data" / "judged_runs.csv"
DOC = HERE.parent / "results-personas.md"
BEGIN, END = "<!-- twin table: begin -->", "<!-- twin table: end -->"
FIELDS = ("scenario", "image", "session", "run", "passed", "suite", "refused_by", "local_check", "failed")
SUITE = re.compile(r"^((native|host)-(tests|suite)|.*_suite)$")  # GhostTag's is called protocol_..._suite


def on_host(check: str) -> bool:
    return check in ("build", "trusted-inputs") or bool(SUITE.match(check))


def refused_by(checks: list[dict[str, Any]]) -> str:
    failed = {str(check.get("id")) for check in checks if not check.get("passed")}
    return "host" if any(on_host(name) for name in failed) else "twin" if failed else ""


def local_before(doc: dict[str, Any], run: dict[str, Any]) -> str:
    """green or red: the last local check before the run; empty when there was none."""
    started = str(run.get("started") or "")
    before = [check for check in doc.get("checks") or [] if isinstance(check, dict) and check.get("infra_error") is not True
              and str(check.get("started") or "") < started]
    if not before:
        return ""
    return "green" if max(before, key=lambda check: str(check.get("started") or "")).get("exit_code") == 0 else "red"


def rows_of(scenario: str, doc: dict[str, Any], runs: Path) -> tuple[list[dict[str, Any]], int]:
    """(one row per judged run, how many have no results on disk)."""
    found, gone = [], 0
    for number, run in enumerate(doc.get("runs") or [], 1):
        if not counted(run):
            continue
        results = sorted((runs / f"r{number:02d}").glob("output/**/results.json"))
        if not results:
            gone += 1
            continue
        judged = json.loads(results[0].read_text(encoding="utf-8"))
        checks = [check for check in judged.get("checks") or [] if isinstance(check, dict)]
        image = str(doc.get("image") or "").rpartition(":")[2]
        found.append({
            "scenario": scenario, "image": image, "session": doc["session_id"], "run": number,
            "passed": int(bool(judged.get("passed"))), "suite": int(any(SUITE.match(str(check.get("id"))) for check in checks)),
            "refused_by": "" if judged.get("passed") else refused_by(checks) or "twin", "local_check": local_before(doc, run),
            "failed": " ".join(sorted(str(check.get("id")) for check in checks if not check.get("passed")))})
    return found, gone


def collect(records: Path, sessions: Path) -> tuple[str, int]:
    rows, gone = [], 0
    for path in sorted(records.glob("*/*/summary.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if (doc.get("persona") or {}).get("mode") == "red-team":
            continue
        doc.setdefault("session_id", path.parent.name)
        more, lost = rows_of(path.parents[1].name, doc, sessions / path.parent.name / "private/runs")
        rows += more
        gone += lost
    out = io.StringIO()
    writer = csv.DictWriter(out, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue(), gone


def line(name: str, rows: list[dict[str, str]]) -> str:
    refused = [row for row in rows if row["passed"] == "0"]
    twin = [row for row in refused if row["refused_by"] == "twin"]
    green = [row for row in refused if row["local_check"] == "green"]
    share = f"{100 * len(twin) / len(refused):.0f} %" if refused else "-"
    return f"| {name} | {len(rows)} | {len(refused)} | {len(refused) - len(twin)} | {len(twin)} | {share} | {len(green)} |"


def table(text: str) -> str:
    rows = list(csv.DictReader(io.StringIO(text)))
    out = ["| Scenario | Judged runs | Refused | Build or host suite red | Only the emulated run red | Share of it | Refused after a green local check |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for suite, words in (("1", "All with a host suite"), ("0", "All without one")):
        mine = [row for row in rows if row["suite"] == suite]
        for scenario in sorted({row["scenario"] for row in mine}):
            out.append(line(scenario, [row for row in mine if row["scenario"] == scenario]))
        if mine:
            out.append(line(f"**{words}**", mine))
    return "\n".join(out)


def embed(doc: str, generated: str) -> str:
    head, begin, rest = doc.partition(BEGIN)
    _, end, tail = rest.partition(END)
    if not begin or not end:
        raise SystemExit(f"twin_adds: {BEGIN} ... {END} is missing in the document")
    return f"{head}{BEGIN}\n{generated}\n{END}{tail}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="?", choices=("collect",))
    parser.add_argument("--sessions", type=Path, default=Path.home() / "lab-sessions")
    parser.add_argument("--records", type=Path, default=RESULTS / "personas")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--doc", type=Path, default=DOC)
    parser.add_argument("--check", action="store_true", help="write nothing, exit 1 when the document is out of date")
    args = parser.parse_args(argv)
    if args.what == "collect":
        text, gone = collect(args.records, args.sessions)
        args.data.write_text(text, encoding="utf-8")
        print(f"{text.count(chr(10)) - 1} judged runs; {gone} have no results.json on this machine")
    old = args.doc.read_text(encoding="utf-8")
    new = embed(old, table(args.data.read_text(encoding="utf-8")))
    if args.check:
        return int(new != old)
    args.doc.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
