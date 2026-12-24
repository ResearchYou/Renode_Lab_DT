#!/usr/bin/env python3
"""Judge the stored logs of finished runs again with the validator of a scenario tree.

    rejudge.py SCENARIO --tree DIR [--match GLOB ...] [--level N] [--out DIR] [ROOT ...]

Every run on disk that kept its evidence logs is a test case for the validator: persona
firmwares, references at many draws, matrix mutants. After a change to a validator this says,
without a cluster run, which verdicts move. The default roots are ~/lab-sessions and ~/lab-runs.

A moved verdict is a question, not an answer: an old run was made with the stimulus of its own
image, so compare runs of one image, and run the firmware again before a verdict is called wrong.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import (ADAPTERS, CRASH, FAIL, PASS, UNJUDGED, Adapter, find_logs, judge,  # noqa: E402
                      stored_verdicts)

ROOTS = (Path.home() / "lab-sessions", Path.home() / "lab-runs")
#: run and session names of each scenario
NAMES = {"aqualine": ("aql*",), "voltchain": ("bms*",), "halo": ("hc*",), "vangate": ("vg*",),
         "quakenet": ("qn*",), "skypatch": ("sp*",)}


@dataclass
class Rejudged:
    run: str
    image: str
    before: dict[str, str]
    now: dict[str, str]
    detail: dict[str, str] = field(default_factory=dict)

    @property
    def moved(self) -> dict[str, tuple[str, str]]:
        return {c: (self.before[c], v) for c, v in self.now.items()
                if c in self.before and self.before[c] != v}

    @property
    def crashed(self) -> bool:
        return CRASH in self.now


def overall(verdicts: dict[str, str]) -> str:
    values = set(verdicts.values())
    return "void" if UNJUDGED in values else "fail" if FAIL in values else "pass" if values else "none"


def stored_runs(adapter: Adapter, roots: list[Path], match: list[str]) -> list[tuple[str, Path]]:
    """(name, run directory) of every run below the roots whose evidence files are all there."""
    found = []
    for root in roots:
        for metrics in sorted(root.glob("*/**/metrics.json")):
            run = metrics.parent
            if any((p / "metrics.json").is_file() for p in run.parents if p != root and root in p.parents):
                continue  # a metrics file the run itself wrote, inside its collected output
            name = str(run.relative_to(root))
            if any(fnmatch.fnmatch(name.split("/")[0], m) or fnmatch.fnmatch(name, m) for m in match) \
                    and find_logs(adapter, run):
                found.append((name.replace("/private/runs/", "/"), run))
    return found


def image_of(run: Path) -> str:
    try:
        return str(json.loads((run / "metrics.json").read_text()).get("image", "")).rsplit("/", 1)[-1]
    except (OSError, ValueError):
        return ""


def options_for(run: Path, adapter: Adapter) -> dict[str, str]:
    """The level the run itself recorded, when the validator takes one."""
    if "level" not in adapter.options:
        return {}
    for path in (run / "output/output/results.json", run / "results.json"):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            level = data.get("run", {}).get("level")
            if level is not None:
                return {"level": str(level)}
    return {}


def rejudge(adapter: Adapter, tree: Path, runs: list[tuple[str, Path]], jobs: int) -> list[Rejudged]:
    def one(item: tuple[str, Path]) -> Rejudged:
        name, run = item
        logs = find_logs(adapter, run)
        assert logs is not None
        got = judge(adapter, tree, logs, options_for(run, adapter))
        before = {c: v for c, v in stored_verdicts(run).items() if c in got}
        moved = {c for c in before if before[c] != got[c][0]} | ({CRASH} & set(got))
        return Rejudged(name, image_of(run), before, {c: v for c, (v, _) in got.items()},
                        {c: got[c][1][:240] for c in moved})
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(one, runs))


def render(name: str, commit: str, rows: list[Rejudged]) -> str:
    by_image: dict[str, list[Rejudged]] = defaultdict(list)
    for row in rows:
        by_image[row.image or "?"].append(row)
    lines = [f"# Stored runs judged again: {name}", "", f"Validator `{commit}`, {len(rows)} runs; {sum(not r.before for r in rows)} of them kept no "
             "verdict, so nothing can move there.", "",
             "| Image | Runs | Pass now | Fail now | Void now | Runs with a moved check | Verdict pass to fail or void | Verdict fail or void to pass |",
             "|---|---|---|---|---|---|---|---|"]
    for image, group in sorted(by_image.items()):
        now = Counter(overall(r.now) for r in group)
        known = [r for r in group if r.before]
        down = sum(overall(r.before) == "pass" != overall(r.now) for r in known)
        up = sum(overall(r.before) != "pass" == overall(r.now) for r in known)
        lines.append(f"| {image} | {len(group)} | {now['pass']} | {now['fail']} | {now['void']} | "
                     f"{sum(bool(r.moved) for r in group)} | {down} | {up} |")
    lines += ["", "## Moved checks", "", "| Run | Check | Stored | Now | Message now |", "|---|---|---|---|---|"]
    for row in rows:
        for check, (old, new) in row.moved.items():
            text = row.detail.get(check, "").replace("|", "/")
            lines.append(f"| {row.run} | {check} | {old} | {new} | {text[:160]} |")
    lines += [f"| {r.run} | {CRASH} | - | - | {r.detail[CRASH]} |" for r in rows if r.crashed]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=sorted(ADAPTERS))
    parser.add_argument("roots", type=Path, nargs="*", default=list(ROOTS))
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--commit", default="?")
    parser.add_argument("--match", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    adapter = ADAPTERS[args.scenario]
    runs = stored_runs(adapter, args.roots, args.match or list(NAMES[args.scenario]))
    rows = rejudge(adapter, args.tree, runs, args.jobs)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"rejudge-{args.scenario}.md").write_text(render(args.scenario, args.commit, rows), encoding="utf-8")
    (args.out / f"rejudge-{args.scenario}.json").write_text(
        json.dumps([{**asdict(r), "moved": r.moved} for r in rows], indent=1) + "\n", encoding="utf-8")
    print(f"{args.scenario}: {len(rows)} runs, {sum(not r.before for r in rows)} without a stored verdict, "
          f"{sum(bool(r.moved) for r in rows)} with a moved check, "
          f"{sum(r.crashed for r in rows)} validator crashes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
