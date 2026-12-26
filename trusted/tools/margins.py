#!/usr/bin/env python3
"""How far the reference stays from every limit: writes docs/margins.json (lab.margins/1).

    margins.py native COUNT [FIRST] [--workers N] [--commit SHA]
                                         fly COUNT random seed pairs with trusted/hostfly; keep image rows
    margins.py runs TAG[,TAG...] DIR... [--commit SHA]
                                         read flight directories (plant.csv, events.log) of real runs;
                                         keep native rows

The rules are the validator's own. Native flights cannot measure the loop latency. FIRST seeds the
random choice of flight seeds (default 11). A row's drawn field says where it was measured: native
rows start "native", image rows start "Renode". The file's head names the images (image and
image_commit) and the commit of the image rows (commit, as in CarpatSat) and of the native rows
(native_commit). --workers overrides WORKERS (keep it at 2 on a shared machine).
"""

from __future__ import annotations

import concurrent.futures
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import seed_pair  # noqa: E402
import validate  # noqa: E402

fm = validate.fm
OUT = ROOT / "docs" / "margins.json"
WORKERS = 4
# "Exactly 1000 us" and "no early write" are met or not: a distance from them means nothing.
EXACT = ("largest pulse before ARM", "largest pulse from", "FAILSAFE_LAND writes before")
TIMING = "median time from an IMU sample to its LOOP write"  # native code takes no virtual time


def measure(flight: Path) -> list[tuple]:
    """Every (check, quantity, unit, sense, limit, scale, value) of one flight."""
    rows, events = validate._read_flight(flight)
    kind, fault_t = fm.fault_event(events)
    metrics, out = fm.measure(rows, events), []
    validate._read_flight.cache_clear()
    for cid in validate.FLIGHT_IDS:
        if cid == "anti-windup" and kind == "stuck":
            continue
        args = (metrics[cid], fault_t) if cid == "failsafe-landing" else (metrics[cid],)
        for rule in getattr(validate, "rules_" + cid.replace("-", "_"))(*args):
            if rule.what.startswith(EXACT):
                continue
            what, unit, low, high, value, scale = rule.what, rule.unit, rule.low, rule.high, rule.value, None
            if value is None:
                if "LOOP write" in what:
                    continue
                raise SystemExit(f"{flight}: {rule}")
            if what == "landing":  # 60 s is a deadline: what counts is the share of the time after the fault
                what, unit, high, value = "share of the time from the fault to 60 s used to land", "", 1.0, (
                    (value - fault_t) / (high - fault_t))
            elif unit == "%":
                scale = 100 - low
            elif what.startswith("time from the"):
                what = "time from the " + ("stuck fault" if kind == "stuck" else "last sample of a missing barometer") + " to FAILSAFE_LAND"
            if high < math.inf:
                out.append((cid, what, unit, "max", high, scale, value))
            if low > -math.inf:
                out.append((cid, what, unit, "min", low, scale, value))
    return out


def fly(job: tuple[str, int]) -> tuple[int, list]:
    exe, seed = job
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([exe, str(seed), tmp], check=True, timeout=300)
        return seed, [value for value in measure(Path(tmp)) if value[1] != TIMING]


def table(flights) -> list[dict]:
    worst: dict[tuple, list] = {}
    for draw, values in flights:
        for *key, value in values:
            entry = worst.setdefault(tuple(key), [value, draw, 0])
            entry[2] += 1
            if (value > entry[0]) == (key[3] == "max") and value != entry[0]:
                entry[:2] = [value, draw]
    out = []
    for (cid, what, unit, sense, limit, scale), (value, draw, count) in worst.items():
        value = round(value, 4)
        margin = (limit - value if sense == "max" else value - limit) / abs(scale or limit)
        out.append({"check": cid, "quantity": what, "unit": unit, "sense": sense, "limit": limit, "worst": value,
                    "worst_draw": f"seed {draw}", "draws": count, "margin": round(margin, 3)} | (
                        {"scale": scale} if scale else {}))
    return out


def option(argv: list[str], name: str) -> tuple[list[str], str | None]:
    """Remove `--name VALUE` from argv and return it."""
    if name not in argv:
        return argv, None
    i = argv.index(name)
    if i + 1 >= len(argv):
        raise SystemExit(f"{name} needs a value")
    return argv[:i] + argv[i + 2:], argv[i + 1]


def kind(row: dict) -> str:
    """Where a row was measured, from its drawn field (CarpatSat's field name)."""
    return "native" if str(row.get("drawn", "")).startswith("native") else "image"


def git_head() -> str:
    done = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip()


def table_markdown(doc: dict) -> str:
    """The margins table of docs/INSTRUCTOR.md, both native and image rows beside each other."""
    native = {(r["check"], r["quantity"], r["sense"]): r for r in doc["margins"] if kind(r) == "native"}
    image = {(r["check"], r["quantity"], r["sense"]): r for r in doc["margins"] if kind(r) == "image"}
    keys = list(dict.fromkeys(list(native) + list(image)))
    keys.sort(key=lambda key: min(r["margin"] for r in (native.get(key), image.get(key)) if r))
    def cell(row, field):
        return f"{row[field]:g}" if row and field == "worst" else (f"{row[field]:.0%}" if row else "–")
    lines = ["| Check | Quantity | Limit | Native worst | Native margin | Image worst | Image margin | Draws (native / image) |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for key in keys:
        n, im = native.get(key), image.get(key)
        any_row = n or im
        unit = "" if any_row["unit"] == "1" else f" {any_row['unit']}"
        limit = any_row["limit"]
        sign = "max" if any_row["sense"] == "max" else "min"
        draws = f"{n['draws'] if n else 0} / {im['draws'] if im else 0}"
        lines.append(f"| `{key[0]}` | {key[1]} | {sign} {limit:g}{unit} | {cell(n, 'worst')} | {cell(n, 'margin')} | "
                     f"{cell(im, 'worst')} | {cell(im, 'margin')} | {draws} |")
    return "\n".join(lines)


def write_instructor_table(doc: dict) -> None:
    page = ROOT / "docs" / "INSTRUCTOR.md"
    text = page.read_text()
    block = "<!-- margins -->\n" + table_markdown(doc) + "\n<!-- /margins -->"
    if "<!-- margins -->" in text:
        head, _, rest = text.partition("<!-- margins -->")
        _, _, tail = rest.partition("<!-- /margins -->")
        page.write_text(head + block + tail)
    else:
        head, marker, tail = text.partition("\nFlags:\n")
        if not marker:
            raise SystemExit("docs/INSTRUCTOR.md has no Flags: section for the margins table")
        page.write_text(head + "\n" + block + "\n" + marker + tail)


def main(argv: list[str]) -> int:
    argv, workers = option(argv, "--workers")
    argv, commit_opt = option(argv, "--commit")
    existing = json.loads(OUT.read_text()) if OUT.is_file() else {}
    old = existing.get("margins", [])
    old_image = [row for row in old if kind(row) == "image"]
    old_native = [row for row in old if kind(row) == "native"]
    if len(argv) >= 2 and argv[0] == "native":
        count, rng = int(argv[1]), random.Random(int(argv[2]) if len(argv) > 2 else 11)
        first = [rng.randrange(1, 2_000_000_000) for _ in range(count)]
        seeds = [seed for one in first for seed in (one, seed_pair.second_seed(one))]
        with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(int(workers or WORKERS)) as pool:
            exe = f"{tmp}/fly"
            subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(ROOT / "reference/firmware"), exe],
                           check=True)
            rows = table(pool.map(fly, [(exe, seed) for seed in seeds]))
        drawn = f"native {count} random evaluations of two flights (trusted/hostfly, FIRST {int(argv[2]) if len(argv) > 2 else 11})"
        rows = [row | {"drawn": drawn} for row in rows]
        image_tags = existing.get("image", "none: native flights with trusted/hostfly")
        image_commit = existing.get("image_commit", existing.get("commit"))
        native_commit = commit_opt or git_head()
        doc = {"schema": "lab.margins/1", "commit": image_commit, "image_commit": image_commit,
               "native_commit": native_commit, "image": image_tags,
               "margins": old_image + rows,
               "not_numeric": ["trusted-inputs", "build", "native-tests", "run-completes"]}
    elif len(argv) >= 3 and argv[0] == "runs":
        tags = [tag for tag in argv[1].split(",") if tag]
        flights = [Path(path) for path in argv[2:]]
        rows = table(((validate._seed(flight) or flight.name), measure(flight)) for flight in flights)
        drawn = f"Renode, {len(flights)} flights on the emulator ({', '.join(tags)})"
        rows = [row | {"drawn": drawn} for row in rows]
        image_commit = commit_opt or git_head()
        native_commit = existing.get("native_commit", existing.get("commit"))
        doc = {"schema": "lab.margins/1", "commit": image_commit, "image_commit": image_commit,
               "native_commit": native_commit, "image": tags,
               "margins": rows + old_native,
               "not_numeric": ["trusted-inputs", "build", "native-tests", "run-completes"]}
    else:
        print(__doc__, file=sys.stderr)
        return 2
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    write_instructor_table(doc)
    for kind_name, group in (("native", [r for r in doc["margins"] if kind(r) == "native"]),
                             ("image", [r for r in doc["margins"] if kind(r) == "image"])):
        print(f"{kind_name}: {len(group)} rows")
        for row in sorted(group, key=lambda row: row["margin"]):
            print(f"{row['margin']:6.0%}  {row['check']:20} {row['quantity'][:66]:66} {row['worst']:g} of {row['limit']:g} "
                  f"{row['unit']} ({row['draws']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
