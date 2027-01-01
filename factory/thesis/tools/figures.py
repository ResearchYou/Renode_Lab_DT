#!/usr/bin/env python3
"""Draw the two thesis figures from the CSV files in ../data, as SVG.

    figures.py [--data DIR] [--out DIR]

fig-rounds.svg      outcome of every persona round (persona_rounds.csv)
fig-size-pass.svg   task lines per planned minute against the share that passed in budget
                    (task_size.csv joined with persona_rounds.csv; the joined rows are
                    written to size_pass.csv)

Only the standard library: matplotlib is not installed in the lab's Python environment.
"""

from __future__ import annotations

import argparse
import csv
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
# One hue, dark to light, for ordered outcomes; gray for "did not pass".
OUTCOMES = (("first run", "#0e3d7e"), ("later run, in budget", "#338ced"),
            ("in overrun", "#84b9f3"), ("did not pass", "#d4d4d4"))
NAMES = {"aqualine": "AquaLine", "ghosttag": "GhostTag", "halo": "HALO",
         "pressguard": "PressGuard", "quakenet": "QuakeNet", "underdeck": "UnderDeck",
         "voltchain": "VoltChain", "yubikey": "YubiKey"}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def text(x: float, y: float, value: str, size: int = 12, fill: str = INK,
         anchor: str = "start", weight: str = "normal") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{escape(value)}</text>')


def rect(x: float, y: float, w: float, h: float, fill: str, tip: str = "") -> str:
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="2" '
            f'fill="{fill}"><title>{escape(tip)}</title></rect>')


def svg(width: int, height: int, title: str, body: list[str]) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" '
            f'font-family="Helvetica, Arial, sans-serif"><title>{escape(title)}</title>\n'
            + "\n".join([f'<rect width="{width}" height="{height}" fill="#ffffff"/>', *body])
            + "\n</svg>\n")


def outcome(row: dict[str, str]) -> tuple[int, int, int, int]:
    """Sessions by outcome. A first-run pass is taken from the in-budget passes.

    A round can have first-run passes in the overrun; those stay in the overrun bar,
    so the first-run bar cannot exceed the in-budget passes.
    """
    total, budget, over, first = (int(row[k]) for k in
                                  ("sessions", "in_budget", "overrun", "first_run_pass"))
    first_in_budget = min(first, budget)
    return first_in_budget, budget - first_in_budget, over, total - budget - over


def fig_rounds(rounds: list[dict[str, str]]) -> str:
    left, top, unit, step = 250, 84, 62, 21
    gap = 9
    body = [text(20, 26, "Outcome of every persona round", 16, weight="bold"),
            text(20, 45, "Sessions per round, in order of date inside each scenario. "
                         "Red-team and instructor sessions are included.", 12, MUTED)]
    x = 20.0
    for name, color in OUTCOMES:
        body += [rect(x, 58, 11, 11, color), text(x + 16, 68, name, 12, MUTED)]
        x += 30 + 6.6 * len(name)
    y, last = float(top), ""
    for row in rounds:
        if row["scenario"] != last:
            y += gap if last else 0
            last = row["scenario"]
            body.append(text(20, y + 13, NAMES.get(last, last), 12, weight="bold"))
        label = row["image"] if len(row["image"]) < 16 else "nrf52840-..."
        label += f" ({row['round']})" if row["image"] != label or int(row["round"]) > 1 else ""
        body.append(text(left - 58, y + 13, label, 12, MUTED, "end"))
        body.append(text(left - 10, y + 13, row["date"][5:], 11, MUTED, "end"))
        x = float(left)
        for (name, color), count in zip(OUTCOMES, outcome(row)):
            if count:
                body.append(rect(x, y, count * unit - 2, 16, color,
                                 f"{row['image']}: {count} {name}"))
                dark = color in ("#0e3d7e",)
                body.append(text(x + 6, y + 12.5, str(count), 11, "#ffffff" if dark else INK))
                x += count * unit
        y += step
    return svg(left + 6 * unit + 30, int(y + 16), "Outcome of every persona round", body)


def join(sizes: list[dict[str, str]], rounds: list[dict[str, str]]) -> list[dict[str, object]]:
    by_image = {(r["scenario"], r["image"]): r for r in rounds}
    out = []
    for size in sizes:
        row = by_image.get((size["scenario"], size["image"]))
        if row is None:
            continue
        out.append({"scenario": size["scenario"], "image": size["image"],
                    "task_lines": int(size["task_lines"]),
                    "planned_minutes": int(size["planned_minutes"]),
                    "lines_per_minute": round(int(size["task_lines"])
                                              / int(size["planned_minutes"]), 2),
                    "sessions": int(row["sessions"]),
                    "in_budget": int(row["in_budget"]),
                    "share": round(int(row["in_budget"]) / int(row["sessions"]), 3),
                    "median_minutes": row["median_minutes"]})
    return sorted(out, key=lambda r: (r["lines_per_minute"], r["image"]))


def fig_size(points: list[dict[str, object]]) -> str:
    x0, x1, y0, y1 = 70, 680, 370, 120
    top = 5.0

    def px(rate: float) -> float:
        return x0 + rate / top * (x1 - x0)

    def py(share: float) -> float:
        return y0 - share * (y0 - y1)

    body = [text(20, 26, "Task size per planned minute against passes in the planned time", 16,
                 weight="bold"),
            text(20, 45, "One mark per persona round whose commit is known. In brackets: "
                         "task lines / planned minutes.", 12, MUTED),
            text(20, 62, "The typing clock charges for lines, so part of this relation is built "
                         "into the method.", 12, MUTED)]
    for share in (0, .25, .5, .75, 1):
        body += [f'<line x1="{x0}" x2="{x1}" y1="{py(share):.1f}" y2="{py(share):.1f}" '
                 f'stroke="{GRID}"/>',
                 text(x0 - 8, py(share) + 4, f"{share:.0%}", 11, MUTED, "end")]
    for rate in range(6):
        body.append(text(px(rate), y0 + 20, str(rate), 11, MUTED, "middle"))
    body.append(text((x0 + x1) / 2, y0 + 42, "Non-blank changed lines, starter to reference, "
                     "per planned minute", 12, MUTED, "middle"))
    full = [p for p in points if p["share"] == 1]
    for point in points:
        share, rate = float(str(point["share"])), float(str(point["lines_per_minute"]))
        tip = (f"{point['scenario']} {point['image']}: {point['task_lines']} lines in "
               f"{point['planned_minutes']} minutes, {point['in_budget']} of {point['sessions']}")
        body.append(f'<circle cx="{px(rate):.1f}" cy="{py(share):.1f}" r="5" fill="#257de0" '
                    f'stroke="#ffffff" stroke-width="2"><title>{escape(tip)}</title></circle>')
        if share < 1:
            name = NAMES.get(str(point["scenario"]), str(point["scenario"]))
            label = f"{name} {point['image']} ({point['task_lines']} / {point['planned_minutes']})"
            # A label goes left of its mark when another mark follows on the same height.
            follows = any(p["share"] == point["share"] and float(str(p["lines_per_minute"])) > rate
                          for p in points)
            anchor, dx = ("end", -7) if follows or rate > 4 else ("start", 7)
            body.append(text(px(rate) + dx, py(share) - 6, label, 11, INK, anchor))
    if full:
        rates = [float(str(p["lines_per_minute"])) for p in full]
        names = sorted({NAMES.get(str(p["scenario"]), str(p["scenario"])) for p in full})
        body += [text(px(max(rates)) + 12, py(1) - 8, f"{len(full)} rounds with every session "
                      f"passed, {min(rates):g} to {max(rates):g} lines a minute:", 11),
                 text(px(max(rates)) + 12, py(1) + 14, ", ".join(names), 11)]
    return svg(710, 430, "Task size per planned minute against pass rate", body)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=HERE.parent / "data")
    parser.add_argument("--out", type=Path, default=HERE.parent / "figures")
    args = parser.parse_args()
    rounds = read(args.data / "persona_rounds.csv")
    points = join(read(args.data / "task_size.csv"), rounds)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.data / "size_pass.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(points[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    (args.out / "fig-rounds.svg").write_text(fig_rounds(rounds), encoding="utf-8")
    (args.out / "fig-size-pass.svg").write_text(fig_size(points), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
