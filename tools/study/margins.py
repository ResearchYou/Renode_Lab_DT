#!/usr/bin/env python3
"""How far the reference stays from every limit: writes docs/margins.json (lab.margins/1).

    margins.py native COUNT [FIRST] [--add] [--workers N] [--commit SHA]
                                         fly COUNT random seed pairs with trusted/hostfly; keep image rows;
                                         with --add merge the set into the native rows (worst over all sets,
                                         summed draws, every FIRST in drawn) instead of replacing them
    margins.py runs TAG[,TAG...] DIR... [--commit SHA]
                                         read flight directories (plant.csv, events.log) of real runs;
                                         keep native rows
    margins.py accepted COUNT [FIRST] [--workers N] [--commit SHA]
                                         fly the accepted solution on the same draws, normal and with
                                         the noise sources at zero, and write its class noise rows
                                         (marked with solution accepted_slow_but_right)
    margins.py jump COUNT [FIRST] [--workers N] [--commit SHA]
                                         fly COUNT third flights of level 2 (the barometer jumps) and write the
                                         one quantity only they have; every other mode keeps that row

A reference or accepted row of class noise carries mean, sd, kurtosis, draws, failures,
noise_evidence and sigma; its zero-noise run must leave at most 10 % of the limit.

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
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(HERE))

import seed_pair  # noqa: E402
import validate  # noqa: E402

fm = validate.fm
OUT = ROOT / "docs" / "margins.json"
WORKERS = 4
# "Exactly 1000 us" and "no early write" are met or not: a distance from them means nothing.
EXACT = ("largest pulse before ARM", "largest pulse from", "FAILSAFE_LAND writes before")
TIMING = "median time from an IMU sample to its LOOP write"  # native code takes no virtual time
# The noise rows of the contract: the plant's own sensor noise seen through a correct controller.
NOISE_KEYS = {
    ("hold-accuracy", "mean altitude error in 25-26 s", "max"),
    ("hold-accuracy", "mean altitude error in 25-26 s", "min"),
    ("gust-rejection", "mean altitude error in 18-20 s", "max"),
}
NOISE_SHARE = 0.10  # the same draws with the noise sources at zero leave at most this of the limit


def measure(flight: Path) -> list[tuple]:
    """Every (check, quantity, unit, sense, limit, scale, value) of one flight."""
    rows, events = validate._read_flight(flight)
    kind, fault_t = fm.fault_event(events)
    metrics, out = fm.measure(rows, events), []
    validate._read_flight.cache_clear()
    for cid in validate.FLIGHT_IDS:
        if cid == "anti-windup" and kind in ("stuck", "jump"):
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
                since = ("stuck fault" if kind == "stuck" else
                         ("jump" if kind == "jump" else "last sample of a missing barometer"))
                what = f"time from the {since} to FAILSAFE_LAND"
            if high < math.inf:
                out.append((cid, what, unit, "max", high, scale, value))
            if low > -math.inf:
                out.append((cid, what, unit, "min", low, scale, value))
    return out


def fly(job: tuple[str, int, bool], jump: bool = False) -> tuple[int, list]:
    exe, seed, zero = job
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if k not in ("NO_NOISE", "QUAD_BARO_JUMP")}
        if zero:
            env["NO_NOISE"] = "1"
        if jump:
            env["QUAD_BARO_JUMP"] = "1"
        subprocess.run([exe, str(seed), tmp], check=True, timeout=300, env=env)
        return seed, [value for value in measure(Path(tmp)) if value[1] != TIMING]


def fly_jump(job: tuple[str, int, bool]) -> tuple[int, list]:
    return fly(job, jump=True)


def of_the_jump(row: dict) -> bool:
    """The delay that only level 2's third flight has: too few image draws, so it is measured natively by itself."""
    return "from the jump" in row["quantity"]


def moments_of(values: list[float]) -> list[float]:
    return [sum(v ** k for v in values) for k in (1, 2, 3, 4)]


def moments_add(a: list[float], b: list[float]) -> list[float]:
    return [x + y for x, y in zip(a, b)]


def stats_from_moments(moments: list[float], n: int) -> tuple[float, float, float]:
    """(mean, sd, excess kurtosis) of n values from their raw sums of powers 1..4."""
    s1, s2, s3, s4 = moments
    mean = s1 / n
    m2 = max(s2 / n - mean * mean, 0.0)
    m4 = s4 / n - 4 * mean * s3 / n + 6 * mean * mean * s2 / n - 3 * mean ** 4
    sd = math.sqrt((s2 - n * mean * mean) / (n - 1)) if n > 1 else 0.0
    kurt = (m4 / (m2 * m2) - 3.0) if m2 > 0 else 0.0
    return mean, sd, kurt


def side(sense: str) -> int:
    """+1 for an upper limit, -1 for a lower one: sigma is counted from the mean towards the limit."""
    return {"max": 1, "min": -1}[sense]


def add_noise(row: dict, values: list[float], zero_values: list[float], solution: str | None = None) -> dict:
    """The fields of a class noise row, when its zero-noise flights leave at most 10 % of the limit."""
    key = (row["check"], row["quantity"], row["sense"])
    if key not in NOISE_KEYS or not zero_values:
        return row
    limit, unit = float(row["limit"]), row["unit"]
    zero_mean = sum(zero_values) / len(zero_values)
    zero_worst = max(abs(v) for v in zero_values)
    if abs(zero_mean) > NOISE_SHARE * abs(limit):
        return row
    mean, sd, kurt = stats_from_moments(moments_of(values), len(values))
    failures = sum(1 for v in values if (v > limit if row["sense"] == "max" else v < limit))
    sigma = side(row["sense"]) * (limit - mean) / sd if sd > 0 else math.inf
    out = row | {
        "draws": len(values), "class": "noise", "mean": round(mean, 6), "sd": round(sd, 6), "kurtosis": round(kurt, 4),
        "failures": failures, "sigma": round(sigma, 2),
        "noise_evidence": (f"the same {len(values)} flights with the noise sources at zero leave a mean error "
                           f"of {zero_mean:.4g} {unit} ({abs(zero_mean) / abs(limit):.1%} of the {limit:g} {unit} "
                           f"limit; largest {zero_worst:.4g})"),
        "_moments": moments_of(values), "_zero": [len(zero_values), sum(zero_values), zero_worst]}
    if solution:
        out["solution"] = solution
    return out


def table(flights, zero=None, solution: str | None = None) -> list[dict]:
    worst: dict[tuple, list] = {}
    values_by_key: dict[tuple, list[float]] = {}
    for draw, values in flights:
        for *key, value in values:
            entry = worst.setdefault(tuple(key), [value, draw, 0])
            entry[2] += 1
            if (value > entry[0]) == (key[3] == "max") and value != entry[0]:
                entry[:2] = [value, draw]
            values_by_key.setdefault(tuple(key), []).append(value)
    zero_by_key: dict[tuple, list[float]] = {}
    for draw, values in zero or []:
        for *key, value in values:
            zero_by_key.setdefault(tuple(key), []).append(value)
    out = []
    for (cid, what, unit, sense, limit, scale), (value, draw, count) in worst.items():
        value = round(value, 4)
        margin = (limit - value if sense == "max" else value - limit) / abs(scale or limit)
        row = {"check": cid, "quantity": what, "unit": unit, "sense": sense, "limit": limit, "worst": value,
               "worst_draw": f"seed {draw}", "draws": count, "margin": round(margin, 3)} | (
                   {"scale": scale} if scale else {})
        if zero is not None:
            row = add_noise(row, values_by_key[tuple((cid, what, unit, sense, limit, scale))],
                            zero_by_key.get((cid, what, unit, sense, limit, scale), []), solution)
        out.append(row)
    return out


def drawn_of(count: int, firsts: list[int]) -> str:
    """The drawn field of a native row: per-set evaluations and every FIRST that contributed."""
    return (f"native {count} random evaluations of two flights per set, {len(firsts)} "
            f"{'set' if len(firsts) == 1 else 'sets'} (trusted/hostfly, FIRST {', '.join(map(str, firsts))})")


def firsts_of(row: dict) -> list[int]:
    """The FIRST values recorded in a native row's drawn field (old or current format)."""
    found = re.search(r"FIRST ([0-9, ]+)", str(row.get("drawn", "")))
    return [int(part) for part in re.split(r"[,\s]+", found.group(1).strip()) if part] if found else []


def per_set_of(row: dict) -> int:
    found = re.match(r"native (\d+) random evaluations", str(row.get("drawn", "")))
    if not found:
        raise SystemExit(f"native row has no evaluation count in drawn: {row.get('drawn')!r}")
    return int(found.group(1))


def row_key(row: dict) -> tuple:
    return (row["check"], row["quantity"], row["unit"], row["sense"], row["limit"], row.get("scale"))


def merge_set(old_native: list[dict], new_rows: list[dict], first: int, count: int) -> list[dict]:
    """Add one flown set to the native rows: worst over all sets, summed draws, all FIRST values."""
    kept = [row for row in old_native if row.get("solution") not in (None, "reference")]
    old_native = [row for row in old_native if row.get("solution") in (None, "reference")]
    if not old_native:
        return [row | {"drawn": drawn_of(count, [first])} for row in new_rows] + kept
    if {row_key(row) for row in old_native} != {row_key(row) for row in new_rows}:
        raise SystemExit("the new set's rows do not match the native rows already in the file")
    by_key = {row_key(row): row for row in new_rows}
    out = []
    for old in old_native:
        new = by_key[row_key(old)]
        firsts = firsts_of(old)
        if first in firsts:
            raise SystemExit(f"FIRST {first} is already in the file")
        if per_set_of(old) != count:
            raise SystemExit(f"the file holds {per_set_of(old)} evaluations per set, not {count}")
        sense = old["sense"]
        if new["worst"] != old["worst"] and (new["worst"] > old["worst"]) == (sense == "max"):
            worst, worst_draw = new["worst"], new["worst_draw"]
        else:
            worst, worst_draw = old["worst"], old["worst_draw"]
        limit = old["limit"]
        margin = (limit - worst if sense == "max" else worst - limit) / abs(old.get("scale") or limit)
        merged = old | {"worst": worst, "worst_draw": worst_draw, "draws": old["draws"] + new["draws"],
                        "margin": round(margin, 3), "drawn": drawn_of(count, firsts + [first])}
        if old.get("class") == "noise" and new.get("class") == "noise":
            moments = moments_add(old["_moments"], new["_moments"])
            zero = [old["_zero"][0] + new["_zero"][0], old["_zero"][1] + new["_zero"][1],
                    max(old["_zero"][2], new["_zero"][2])]
            mean, sd, kurt = stats_from_moments(moments, merged["draws"])
            zero_mean = zero[1] / zero[0]
            merged |= {"mean": round(mean, 6), "sd": round(sd, 6), "kurtosis": round(kurt, 4),
                       "failures": old["failures"] + new["failures"],
                       "sigma": round(side(sense) * (limit - mean) / sd, 2) if sd > 0 else 0,
                       "noise_evidence": (f"the same {merged['draws']} flights with the noise sources at zero leave "
                                          f"a mean error of {zero_mean:.4g} {old['unit']} "
                                          f"({abs(zero_mean) / abs(limit):.1%} of the {limit:g} {old['unit']} limit; "
                                          f"largest {zero[2]:.4g})"),
                       "_moments": moments, "_zero": zero}
        out.append(merged)
    return out + kept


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
    mine = [r for r in doc["margins"] if r.get("solution") in (None, "reference")]
    native = {(r["check"], r["quantity"], r["sense"]): r for r in mine if kind(r) == "native"}
    image = {(r["check"], r["quantity"], r["sense"]): r for r in mine if kind(r) == "image"}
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
    add = "--add" in argv
    argv = [part for part in argv if part != "--add"]
    existing = json.loads(OUT.read_text()) if OUT.is_file() else {}
    old = existing.get("margins", [])
    old_image = [row for row in old if kind(row) == "image"]
    old_native = [row for row in old if kind(row) == "native" and not of_the_jump(row)]
    old_jump = [row for row in old if kind(row) == "native" and of_the_jump(row)]
    if len(argv) >= 2 and argv[0] == "native":
        first_value = int(argv[2]) if len(argv) > 2 else 11
        count, rng = int(argv[1]), random.Random(first_value)
        first = [rng.randrange(1, 2_000_000_000) for _ in range(count)]
        seeds = [seed for one in first for seed in (one, seed_pair.second_seed(one))]
        with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(int(workers or WORKERS)) as pool:
            exe = f"{tmp}/fly"
            subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(ROOT / "reference/firmware"), exe],
                           check=True)
            normal = list(pool.map(fly, [(exe, seed, False) for seed in seeds]))
            zero = list(pool.map(fly, [(exe, seed, True) for seed in seeds]))
            rows = table(normal, zero=zero)
        if add:
            rows = merge_set(old_native, rows, first_value, count)
        else:
            accepted = [row for row in old_native if row.get("solution") not in (None, "reference")]
            rows = [row | {"drawn": drawn_of(count, [first_value])} for row in rows] + accepted
        image_tags = existing.get("image", "none: native flights with trusted/hostfly")
        image_commit = existing.get("image_commit", existing.get("commit"))
        native_commit = commit_opt or git_head()
        doc = {"schema": "lab.margins/1", "commit": image_commit, "image_commit": image_commit,
               "native_commit": native_commit, "image": image_tags,
               "margins": old_image + rows + old_jump,
               "not_numeric": ["trusted-inputs", "build", "native-tests", "run-completes"]}
    elif len(argv) >= 2 and argv[0] == "accepted":
        import mutants
        count, first_value = int(argv[1]), int(argv[2]) if len(argv) > 2 else 11
        rng = random.Random(first_value)
        first = [rng.randrange(1, 2_000_000_000) for _ in range(count)]
        seeds = [seed for one in first for seed in (one, seed_pair.second_seed(one))]
        with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(int(workers or WORKERS)) as pool:
            tree = mutants.make("slow_but_right", Path(tmp) / "accepted", mutants.ACCEPTED)
            exe = f"{tmp}/fly"
            subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), exe], check=True)
            normal = list(pool.map(fly, [(exe, seed, False) for seed in seeds]))
            zero = list(pool.map(fly, [(exe, seed, True) for seed in seeds]))
            rows = [row | {"drawn": drawn_of(count, [first_value]) + " accepted_slow_but_right"}
                    for row in table(normal, zero=zero, solution="accepted_slow_but_right")
                    if row.get("class") == "noise"]
        image_tags = existing.get("image", "none: native flights with trusted/hostfly")
        image_commit = existing.get("image_commit", existing.get("commit"))
        native_commit = existing.get("native_commit", existing.get("commit"))
        kept = [row for row in old if row.get("solution") != "accepted_slow_but_right"]
        doc = existing | {"margins": kept + rows,
                          "not_numeric": existing.get("not_numeric", ["trusted-inputs", "build", "native-tests", "run-completes"])}
    elif len(argv) >= 2 and argv[0] == "jump":
        count, first_value = int(argv[1]), int(argv[2]) if len(argv) > 2 else 11
        rng = random.Random(first_value)
        seeds = [seed_pair.third_seed(rng.randrange(1, 2_000_000_000)) for _ in range(count)]
        with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(int(workers or WORKERS)) as pool:
            exe = f"{tmp}/fly"
            subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(ROOT / "reference/firmware"), exe],
                           check=True)
            rows = [row for row in table(pool.map(fly_jump, [(exe, seed, False) for seed in seeds])) if of_the_jump(row)]
        drawn = (f"native {count} flights with a pressure jump, the third flight of level 2 "
                 f"(trusted/hostfly, FIRST {first_value}, commit {commit_opt or git_head()})")
        doc = existing | {"margins": [row for row in old if row not in old_jump] + [row | {"drawn": drawn} for row in rows]}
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
               "margins": rows + old_native + old_jump,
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
