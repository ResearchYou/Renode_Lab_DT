#!/usr/bin/env python3
"""Mutate the evidence of a passing run and see which changes the validator notices.

    evidence_audit.py SCENARIO --tree DIR --run DIR [--set level=1] [--windows 10] [--out DIR]

A grader is a function from logs to verdicts. A mutant of the firmware costs a cluster run; a
mutant of the logs costs about a second on this machine, and it asks the same question from the
other side: if the record had said this, would any check have failed?

Six changes, each applied alone to a copy of the logs of a run that passes:

- silence  every line of one kind of event is removed: the participant never did it;
- gap      one kind of event is missing in one tenth of the run: it stopped for a while;
- thin     only every third event of one kind is kept: it happens at a third of its rate;
- freeze   one numeric field keeps its first value for the whole run;
- cut      every file ends at the same time: the run stopped early;
- console  the participant's own console is emptied: no verdict may move.

A change of an event the participant causes that moves no verdict is a candidate hole. It is a
candidate, not a defect: the statement decides whether the event was required.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import (ADAPTERS, CRASH, FAIL, PASS, Adapter, find_logs, judge, kind_of,  # noqa: E402
                      numeric_fields, time_of)

Line = tuple[int, str, str]  # time in us (that of the line before when it has none), kind, text
Files = dict[str, list[Line]]
CUTS = (0.0, 0.25, 0.5, 0.75, 0.9, 0.97)


@dataclass
class Change:
    op: str
    target: str
    detail: str = ""
    lines: int = 0
    caused: bool = False
    moved: dict[str, str] = field(default_factory=dict)
    #: a check still passes but its message differs: it reads the event and allows the change
    read_by: list[str] = field(default_factory=list)
    passing: list[str] = field(default_factory=list)

    @property
    def noticed(self) -> bool:
        return bool(self.moved)


def load(adapter: Adapter, logs: Path) -> Files:
    files: Files = {}
    for name in adapter.files:
        now = 0
        rows: list[Line] = []
        for text in (logs / name).read_text(encoding="utf-8", errors="replace").splitlines():
            t = time_of(text)
            now = t if t is not None else now
            rows.append((now, kind_of(adapter, text), text))
        files[name] = rows
    return files


def store(files: Files, source: Path, dest: Path) -> None:
    """The changed evidence plus links to whatever else the validator reads (truth, samples)."""
    dest.mkdir(parents=True, exist_ok=True)
    for other in source.iterdir():
        if other.name not in files:
            (dest / other.name).symlink_to(other.resolve())
    for name, rows in files.items():
        (dest / name).write_text("".join(text + "\n" for _, _, text in rows), encoding="utf-8")


def silence(files: Files, kind: str, start: int = 0, end: int | None = None) -> tuple[Files, int]:
    gone = 0
    out: Files = {}
    for name, rows in files.items():
        kept = [r for r in rows
                if not (r[1] == kind and r[0] >= start and (end is None or r[0] < end))]
        gone += len(rows) - len(kept)
        out[name] = kept
    return out, gone


def thin(files: Files, kind: str, keep: int = 3) -> tuple[Files, int]:
    """Keep every `keep`-th event of a kind. Lines at the same time in one file are one event."""
    gone = 0
    out: Files = {}
    for name, rows in files.items():
        kept: list[Line] = []
        index, last = -1, -1
        for row in rows:
            if row[1] == kind:
                if row[0] != last:
                    index, last = index + 1, row[0]
                if index % keep:
                    gone += 1
                    continue
            kept.append(row)
        out[name] = kept
    return out, gone


def freeze(files: Files, kind: str, key: str) -> tuple[Files, int]:
    """The field keeps the value of its first line in each file; counts the lines changed."""
    pattern = re.compile(rf"\b{re.escape(key)}=\S+")
    changed = 0
    out: Files = {}
    for name, rows in files.items():
        first: str | None = None
        new: list[Line] = []
        for t, k, text in rows:
            value = numeric_fields(text).get(key) if k == kind else None
            if value is not None:
                first = value if first is None else first
                if value != first:
                    text = pattern.sub(f"{key}={first}", text, count=1)
                    changed += 1
            new.append((t, k, text))
        out[name] = new
    return out, changed


def cut(files: Files, end: int) -> Files:
    return {name: [r for r in rows if r[0] < end] for name, rows in files.items()}


def run_length(files: Files) -> int:
    return max((rows[-1][0] for rows in files.values() if rows), default=0) + 1


def plan(adapter: Adapter, files: Files, windows: int, freeze_all: bool = False
         ) -> list[tuple[Change, Files]]:
    caused = re.compile(adapter.caused)
    length = run_length(files)
    kinds = Counter(r[1] for name, rows in files.items()
                    if name not in adapter.participant_files for r in rows)
    out: list[tuple[Change, Files]] = []
    for kind, count in kinds.most_common():
        mine = bool(caused.match(kind))
        changed, gone = silence(files, kind)
        out.append((Change("silence", kind, lines=gone, caused=mine), changed))
        if mine and count >= windows:
            for i in range(windows):
                start, end = length * i // windows, length * (i + 1) // windows
                changed, gone = silence(files, kind, start, end)
                if gone:
                    out.append((Change("gap", kind, f"{start / 1e6:.1f}..{end / 1e6:.1f} s",
                                       gone, mine), changed))
        if mine:
            changed, gone = thin(files, kind)
            if gone:
                out.append((Change("thin", kind, "one in three kept", gone, mine), changed))
        if mine or freeze_all:
            keys = {k for name, rows in files.items() if name not in adapter.participant_files
                    for r in rows if r[1] == kind for k in numeric_fields(r[2])}
            for key in sorted(keys - {"t", "t_us", "tick"}):
                changed, touched = freeze(files, kind, key)
                if touched:
                    out.append((Change("freeze", kind, key, touched, mine), changed))
    for fraction in CUTS:
        out.append((Change("cut", f"{fraction:.0%}", f"{length * fraction / 1e6:.1f} s", caused=True),
                    cut(files, int(length * fraction))))
    for name in adapter.participant_files:
        out.append((Change("console", name, lines=len(files[name])), {**files, name: []}))
    return out


def audit(adapter: Adapter, tree: Path, logs: Path, options: dict[str, str] | None = None,
          windows: int = 10, jobs: int = os.cpu_count() or 2) -> tuple[dict[str, tuple[str, str]], list[Change]]:
    base = judge(adapter, tree, logs, options)
    files = load(adapter, logs)
    planned = plan(adapter, files, windows)

    def one(item: tuple[Change, Files]) -> Change:
        change, changed = item
        with tempfile.TemporaryDirectory(prefix="qa-audit-") as tmp:
            dest = Path(tmp) / "logs"
            store(changed, logs, dest)
            got = judge(adapter, tree, dest, options)
        if CRASH in got:
            change.moved = {CRASH: got[CRASH][1]}
            return change
        for check, (verdict, detail) in base.items():
            now, text = got.get(check, ("missing", ""))
            if now != verdict:
                change.moved[check] = now
            elif text != detail:
                change.read_by.append(check)
            if now == PASS:
                change.passing.append(check)
        return change

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return base, list(pool.map(one, planned))


def moved_text(change: Change) -> str:
    return ", ".join(f"{c} ({v})" if v != FAIL else c for c, v in sorted(change.moved.items()))


def grouped(survivors: list[Change], every: list[Change]) -> list[tuple[str, str, str, int, str]]:
    """One row per kind for the gaps (ten windows of one kind are one question), else as is."""
    rows = []
    for kind in dict.fromkeys(c.target for c in survivors):
        gaps = [c for c in survivors if c.target == kind and c.op == "gap"]
        for c in (c for c in survivors if c.target == kind and c.op != "gap"):
            rows.append((c.op, kind, c.detail or "whole run", c.lines, ", ".join(c.read_by)))
        silent = any(c.target == kind and c.op == "silence" for c in survivors)
        if gaps and not silent:
            tried = sum(c.target == kind and c.op == "gap" for c in every)
            where = f"{len(gaps)} of {tried} windows: " + ", ".join(c.detail.removesuffix(" s") for c in gaps)
            readers = sorted({r for c in gaps for r in c.read_by})
            rows.append(("gap", kind, where if len(gaps) < tried else f"every one of {tried} windows",
                         sum(c.lines for c in gaps), ", ".join(readers)))
    order = {"silence": 0, "thin": 1, "gap": 2, "freeze": 3}
    return sorted(rows, key=lambda r: order[r[0]])


def render(name: str, run: str, commit: str, base: dict[str, tuple[str, str]], changes: list[Change]) -> str:
    mine = [c for c in changes if c.caused and c.op in ("silence", "gap", "thin", "freeze")]
    survivors = [c for c in mine if not c.noticed]
    lines = [f"# Evidence audit: {name}", "",
             f"Validator `{commit}` over the logs of `{run}`: {len(base)} checks judged, "
             f"{sum(v == PASS for v, _ in base.values())} pass before any change.", "",
             "| Change | Applied | Noticed | Not noticed |", "|---|---|---|---|"]
    for op in ("silence", "gap", "thin", "freeze"):
        rows = [c for c in mine if c.op == op]
        seen = sum(c.noticed for c in rows)
        lines.append(f"| {op} (events the participant causes) | {len(rows)} | {seen} | {len(rows) - seen} |")
    lines += ["", "## Not noticed by any check", ""]
    if survivors:
        lines += ["| Change | Event | Where | Lines | Checks that read it and allow it |", "|---|---|---|---|---|"]
        lines += [f"| {op} | `{kind}` | {where} | {count} | {readers or 'none'} |"
                  for op, kind, where, count, readers in grouped(survivors, mine)]
    else:
        lines.append("None.")
    lines += ["", "## The run stops early", "", "| Kept | Checks that still pass |", "|---|---|"]
    lines += [f"| {c.target} ({c.detail}) | {', '.join(c.passing) or ('validator crash' if CRASH in c.moved else 'none')} |"
              for c in changes if c.op == "cut"]
    lines += ["", "## The participant's console is empty", ""]
    lines += [f"- `{c.target}`: " + (f"moves {moved_text(c)}: that evidence can be forged"
                                     if c.noticed else "no verdict moves") for c in changes if c.op == "console"] \
        or ["- the participant writes none of the evidence files"]
    lines += ["", "## Which check rests on which event", "",
              "A check rests on an event when removing the event moves its verdict.", "",
              "| Event | Lines | Participant | Checks that move |", "|---|---|---|---|"]
    lines += [f"| `{c.target}` | {c.lines} | {'yes' if c.caused else ''} | {moved_text(c) or 'none'} |"
              for c in changes if c.op == "silence"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=sorted(ADAPTERS))
    parser.add_argument("--tree", type=Path, required=True, help="exported scenario tree")
    parser.add_argument("--run", type=Path, required=True, help="run directory of a passing run")
    parser.add_argument("--commit", default="?", help="commit of the tree, for the report")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="validator option, for example level=1")
    parser.add_argument("--windows", type=int, default=10)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    adapter = ADAPTERS[args.scenario]
    options = dict(item.split("=", 1) for item in args.set)
    logs = find_logs(adapter, args.run)
    if logs is None:
        parser.error(f"{args.run} does not hold {', '.join(adapter.files)}")
    base, changes = audit(adapter, args.tree, logs, options, args.windows)
    failing = [c for c, (v, _) in base.items() if v != PASS]
    if failing:
        print(f"{args.scenario}: the run does not pass before any change: {', '.join(failing)} "
              f"({base[failing[0]][1]})", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    label = args.run.name
    (args.out / f"evidence-{args.scenario}.md").write_text(
        render(args.scenario, label, args.commit, base, changes), encoding="utf-8")
    (args.out / f"evidence-{args.scenario}.json").write_text(json.dumps(
        {"scenario": args.scenario, "run": label, "commit": args.commit,
         "changes": [asdict(c) for c in changes]}, indent=1) + "\n", encoding="utf-8")
    mine = [c for c in changes if c.caused and c.op != "cut"]
    print(f"{args.scenario}: {len(changes)} changes, {len(mine)} of participant events, "
          f"{sum(not c.noticed for c in mine)} not noticed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
