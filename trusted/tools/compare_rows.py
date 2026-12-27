#!/usr/bin/env python3
"""Compare variant judge.json failed lists with the EXPECTED rows (always=, without host-tests).

    compare_rows.py EXPECTED ROW_DIR

Needs labkit on PYTHONPATH (factory/kit on this machine, /opt/labkit in a pod).

ROW_DIR holds one ``<name>-s<seed>/judge.json`` directory per flown variant row (the layout
of run_tm06_variants.sh's output).  A row matches when the judge's failed check ids (order
ignored, ``host-tests`` ignored because a board flight does not run the host suite) equal the
row's ``always=`` ids without ``host-tests``, and a row named in EXPECTED was flown at least
at seed 1 and seed 2.  A row whose name is not in EXPECTED, a missing judge.json, a crash or
a void verdict, a missing seed, or a failed set that differs is reported and exits 1.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from labkit.matrix import parse_expected


def expected_rows(expected_text: str, levels=("1", "2")) -> dict[str, dict]:
    """Row name -> {level: always set without host-tests} from an EXPECTED file."""
    rows: dict[str, dict] = {}
    for level in levels:
        try:
            exp = parse_expected(expected_text, level)
        except Exception:
            continue
        for name, entry in exp.mutants.items():
            # A board flight runs no host suite: a starter's run checks are its _anyway row's.
            entry = exp.mutants.get(f"{name}_anyway", entry)
            rows.setdefault(name, {})[str(level)] = set(entry.always) - {"host-tests"}
    return rows


def expected_failed(rows: dict[str, dict], name: str, level: str | None = None) -> set[str]:
    if name not in rows:
        raise KeyError(f"row {name!r} is not in EXPECTED")
    by_level = rows[name]
    if level is not None:
        if level not in by_level:
            raise KeyError(f"row {name!r} is not a level {level} row")
        return by_level[level]
    sets = set(frozenset(v) for v in by_level.values())
    if len(sets) != 1:
        raise ValueError(f"row {name!r} has different always= at different levels: {by_level}")
    return set(next(iter(sets)))


def compare_rows(rows_dir: Path, expected_text: str, seeds=(1, 2)) -> dict:
    """Judge.json rows in ``rows_dir`` against EXPECTED.  Returns counts and each mismatch."""
    rows = expected_rows(expected_text)
    seen: dict[str, dict[int, set[str]]] = {}
    bad: list[str] = []
    for row_dir in sorted(p for p in rows_dir.glob("*-s*") if p.is_dir()):
        path = row_dir / "judge.json"
        stem = row_dir.name
        name, _, seed_text = stem.rpartition("-s")
        if not seed_text.isdigit():
            bad.append(f"{stem}: directory is not <name>-s<seed>")
            continue
        seed = int(seed_text)
        if name in rows:
            try:
                expected_failed(rows, name)
            except ValueError as exc:
                bad.append(str(exc))
                continue
        else:
            bad.append(f"{stem}: row {name!r} is not in EXPECTED")
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])
        except Exception as exc:
            bad.append(f"{stem}: unreadable judge.json ({exc})")
            continue
        if doc.get("void"):
            bad.append(f"{stem}: void checks {doc['void']}")
            continue
        failed = set(doc.get("failed", [])) - {"host-tests"}
        seen.setdefault(name, {})[seed] = failed
        want = expected_failed(rows, name)
        if failed != want:
            bad.append(f"{stem}: failed {sorted(failed)} != always-without-host-tests {sorted(want)}")
    for name, wanted in rows.items():
        if name not in seen:
            continue
        for seed in seeds:
            if seed not in seen[name]:
                bad.append(f"{name}: seed {seed} was not flown")
    flown = sum(len(v) for v in seen.values())
    mismatched_rows = len({b.split(":", 1)[0] for b in bad})
    return {"flown": flown, "rows": len(seen), "expected_rows": len(rows),
            "mismatches": bad, "mismatch_count": mismatched_rows,
            "ok": not bad, "seen": seen}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("expected")
    ap.add_argument("rows_dir")
    args = ap.parse_args(argv)
    result = compare_rows(Path(args.rows_dir), Path(args.expected).read_text(encoding="utf-8"))
    for b in result["mismatches"]:
        print("MISMATCH " + b)
    print(f"ROWS flown={result['flown']} rows={result['rows']} "
          f"mismatches={len(result['mismatches'])} ok={result['ok']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())