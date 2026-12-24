#!/usr/bin/env python3
"""One static page for the instructor: where a class stands on one scenario.

    python3 factory/instructor/class_view.py ~/lab-sessions --round bms09k \\
        --starter ~/lab-sessions/surfaces/bms09k/firmware --output class.html

Reads persona sessions as stand-in students (``<round>--<student>--<time>/private/runs/rNN``
with results.json, metrics.json and firmware.tgz). ``students()`` is the only part that knows
that layout: a platform with real students replaces it and keeps the rest.

The similarity table is a reason to read two solutions side by side, never a finding: short
tasks with one natural solution look alike, and so do all solutions by one language model.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import statistics
import tarfile
from itertools import combinations
from pathlib import Path
from typing import Any

SHINGLE = 12
MAX_SOURCE_BYTES = 2 * 1024 * 1024
SOURCE_RE = re.compile(r"\.(?:c|h|cpp|hpp|cc|cs|py|rs)$")
TOKEN_RE = re.compile(r"[A-Za-z_]\w*|0[xX][0-9a-fA-F]+|\d+|[^\s\w]")
COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
KEYWORDS = frozenset("if else for while do return switch case break continue struct static const void int "
                     "sizeof default goto typedef enum union unsigned signed char bool".split())


def _load(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def students(root: Path, round_name: str) -> list[dict[str, Any]]:
    """``{name, hints, runs: [{results, firmware}]}`` per session, void and broken runs left out."""
    out = []
    for session in sorted(root.glob(f"{round_name}--*--*")):
        runs = []
        for run in sorted((session / "private" / "runs").glob("r*")):
            doc = next((d for p in sorted(run.glob("output/**/results.json")) if (d := _load(p)).get("checks")), {})
            if doc and doc.get("void") is not True:
                runs.append({"results": doc, "firmware": run / "firmware.tgz"})
        hints = _load(session / "private" / "summary.json").get("hints")
        base = name = session.name.split("--")[1]
        again = 2
        while any(person["name"] == name for person in out):  # a second session of the same student
            name, again = f"{base} ({again})", again + 1
        out.append({"name": name, "runs": runs,
                    "hints": len(hints) if isinstance(hints, list) else None})
    return out


def check_rows(people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per check: the run in which each student first passed it, hardest check first."""
    order: dict[str, dict[str, Any]] = {}
    for person in people:
        for run in person["runs"]:
            for check in run["results"]["checks"]:
                order.setdefault(check["id"], {"id": check["id"], "title": check.get("title", ""),
                                               "starter": bool(check.get("in_starter")), "first": {}, "last": {}})
    active = [p for p in people if p["runs"]]
    for row in order.values():
        for person in active:
            states = [next((c.get("passed") for c in r["results"]["checks"] if c["id"] == row["id"]), None)
                      for r in person["runs"]]
            row["first"][person["name"]] = next((i for i, s in enumerate(states, 1) if s is True), None)
            row["last"][person["name"]] = states[-1]
        row["rate"] = sum(s is True for s in row["last"].values()) / len(active)
        row["failed_runs"] = sum(c.get("passed") is False for p in active for r in p["runs"]
                                 for c in r["results"]["checks"] if c["id"] == row["id"])
    return sorted(order.values(), key=lambda r: (r["rate"], -r["failed_runs"]))


def fingerprint(source: str) -> set[tuple[str, ...]]:
    """Token windows with names, numbers and comments made alike: renaming hides nothing."""
    tokens = []
    for token in TOKEN_RE.findall(COMMENT_RE.sub(" ", source)):
        if token[0].isdigit():
            token = "0"
        elif (token[0].isalpha() or token[0] == "_") and token not in KEYWORDS:
            token = "x"
        tokens.append(token)
    return {tuple(tokens[i:i + SHINGLE]) for i in range(len(tokens) - SHINGLE + 1)}


def sources_of(archive: Path) -> dict[str, str]:
    """Source files of an upload, read in memory; nothing is extracted to disk."""
    found: dict[str, str] = {}
    try:
        with tarfile.open(archive) as tar:
            for member in tar:
                if member.isfile() and member.size <= MAX_SOURCE_BYTES and SOURCE_RE.search(member.name):
                    handle = tar.extractfile(member)
                    if handle is not None:
                        found[member.name] = handle.read().decode("utf-8", errors="replace")
    except (OSError, tarfile.TarError, EOFError):
        return {}
    return found


def similarity(people: list[dict[str, Any]], starter: Path | None) -> list[dict[str, Any]]:
    """Shared share of the smaller of two solutions, over code that is not in the starter."""
    given: set[tuple[str, ...]] = set()
    if starter is not None:
        for path in starter.rglob("*"):
            if path.is_file() and SOURCE_RE.search(path.name):
                given |= fingerprint(path.read_text(encoding="utf-8", errors="replace"))
    prints = {}
    for person in people:
        if person["runs"]:
            marks: set[tuple[str, ...]] = set()
            for text in sources_of(person["runs"][-1]["firmware"]).values():
                marks |= fingerprint(text)
            prints[person["name"]] = marks - given
    rows = []
    for a, b in combinations(sorted(prints), 2):
        smaller = min(len(prints[a]), len(prints[b]))
        if smaller:
            rows.append({"a": a, "b": b, "share": len(prints[a] & prints[b]) / smaller, "size": smaller})
    return sorted(rows, key=lambda r: -r["share"])


CSS = """
:root { --bg:#f6f7f9; --panel:#fff; --ink:#1d2330; --muted:#5b6472; --line:#d9dde4; --pass:#1a7f43;
  --soft:#e3f4e9; --fail:#b42318; --fsoft:#fde8e6; }
@media (prefers-color-scheme: dark) { :root { --bg:#12151b; --panel:#1b2029; --ink:#e6e9ef; --muted:#9aa3b2;
  --line:#2e3542; --pass:#5fd68d; --soft:#16321f; --fail:#ff8a80; --fsoft:#3a1a17; } }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui,sans-serif; }
main { max-width:1100px; margin:0 auto; padding:28px 20px 60px; }
h1 { font-size:26px; } h2 { font-size:19px; margin:32px 0 8px; } p, .muted { color:var(--muted); }
.wrap { overflow-x:auto; } table { border-collapse:collapse; background:var(--panel); min-width:60%; }
th, td { padding:6px 10px; border:1px solid var(--line); text-align:left; } th { font-weight:600; }
td.n { text-align:center; font-variant-numeric:tabular-nums; } td.ok { background:var(--soft); color:var(--pass); }
td.no { background:var(--fsoft); color:var(--fail); }
"""


def _esc(value: Any) -> str:
    return html.escape(str(value))


def _table(head: list[str], rows: list[str]) -> str:
    return ('<div class="wrap"><table><tr>' + "".join(f"<th>{_esc(h)}</th>" for h in head) + "</tr>"
            + "".join(f"<tr>{r}</tr>" for r in rows) + "</table></div>")


def render(people: list[dict[str, Any]], pairs: list[dict[str, Any]], round_name: str) -> str:
    active = [p for p in people if p["runs"]]
    title = round_name
    if active:
        title = (active[0]["runs"][-1]["results"].get("scenario") or {}).get("title") or round_name
    first_pass = {p["name"]: next((i for i, r in enumerate(p["runs"], 1) if r["results"].get("passed") is True), None)
                  for p in active}
    passed = [n for n in first_pass.values() if n]
    rows = check_rows(people) if active else []
    names = [p["name"] for p in active]

    student_rows = []
    for p in people:
        last = p["runs"][-1]["results"] if p["runs"] else {}
        task, score = last.get("task") or {}, last.get("score") or {}
        failing = [c.get("title", c["id"]) for c in last.get("checks", []) if c.get("passed") is False]
        run = first_pass.get(p["name"])
        state = (f'<td class="n ok">run {run}</td>' if run else '<td class="n no">no</td>' if p["runs"]
                 else '<td class="n">no judged run</td>')
        student_rows.append(
            f"<td>{_esc(p['name'])}</td>{state}<td class=\"n\">{len(p['runs'])}</td>"
            f"<td class=\"n\">{_esc(score.get('percent', '-'))}</td>"
            f"<td class=\"n\">{task.get('checks_passed', '-')} / {task.get('checks_total', '-')}</td>"
            f"<td class=\"n\">{'-' if p['hints'] is None else p['hints']}</td><td>{_esc('; '.join(failing[:3]))}"
            f"{f' and {len(failing) - 3} more' if len(failing) > 3 else ''}</td>")
    check_html = []
    for r in rows:
        cells = "".join(
            f'<td class="n ok">{r["first"][n]}</td>' if r["last"][n] is True
            else f'<td class="n no">{"lost" if r["first"][n] else "never"}</td>' if r["last"][n] is False
            else '<td class="n">-</td>' for n in names)
        tag = ' <span class="muted">(starter)</span>' if r["starter"] else ""
        check_html.append(f"<td>{_esc(r['title'])}{tag}</td><td class=\"n\">{100 * r['rate']:.0f} %</td>"
                          f"<td class=\"n\">{r['failed_runs']}</td>{cells}")
    middle = statistics.median(p["share"] for p in pairs) if pairs else 0.0
    pair_html = [f"<td>{_esc(p['a'])}</td><td>{_esc(p['b'])}</td><td class=\"n\">{100 * p['share']:.0f} %</td>"
                 f"<td class=\"n\">{p['size']}</td>" for p in pairs[:15]]
    summary = (f"{len(people)} students, {len(active)} with a judged run, {len(passed)} passed"
               + (f", median {statistics.median(passed):g} runs to the first pass" if passed else "") + ".")
    parts = [f"<h1>{_esc(title)}: the class</h1><p>{_esc(round_name)}. {summary}</p>",
             "<h2>Students</h2>", _table(["Student", "Passed", "Runs", "Score %", "Beyond the starter", "Hints",
                                          "Failing in the last run"], student_rows),
             "<h2>Checks, hardest first</h2><p>Number: the run in which the student first passed the check. "
             "Never: no run passed it. Lost: passed once, fails in the last run. A check nobody passes is as "
             "likely a problem of the grader or the statement as of the class.</p>",
             _table(["Check", "Pass now", "Failed runs"] + names, check_html)]
    if pairs:
        parts += [f"<h2>Similar solutions</h2><p>Share of the smaller solution's new code found in the other, "
                  f"names and numbers ignored. Median pair: {100 * middle:.0f} %. A pair far above the median is a "
                  "reason to read both, not a finding.</p>",
                  _table(["A", "B", "Shared", "Size (token windows)"], pair_html)]
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{_esc(title)}: the class</title><style>{CSS}'
            f"</style></head><body><main>{''.join(parts)}</main></body></html>\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sessions", type=Path)
    parser.add_argument("--round", required=True, help="first part of the session names, e.g. bms09k")
    parser.add_argument("--starter", type=Path, help="starter firmware; its code does not count as shared")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.starter is not None and not args.starter.is_dir():
        parser.error(f"no starter directory {args.starter}")
    people = students(args.sessions, args.round)
    if not people:
        parser.error(f"no sessions {args.round}--* in {args.sessions}")
    # Without the starter every pair would look alike, so no table rather than a misleading one.
    pairs = similarity(people, args.starter) if args.starter is not None else []
    args.output.write_text(render(people, pairs, args.round), encoding="utf-8")
    print(f"{args.output}: {len(people)} students")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
