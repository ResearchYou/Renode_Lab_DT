#!/usr/bin/env python3
"""Is a `lab batch` pack the tree its commit and rows say it is?

    pack-check --worktree WT --commit REV --level N --pack DIR --rows FILE [--rows FILE ...] \\
               --generate 'COMMAND with {out} and {level}' [--given GLOB ...] [--image NAME:TAG] \\
               [--expected FILE] [--json]

The commit is unpacked with `git archive` into scratch below $TMPDIR (the worktree is never
touched).  The scenario's pack command runs in that copy with `{out}` a fresh path in scratch
and `{level}` the level, and PYTHONPATH pointing at the hub's factory/kit.  Every label a rows
file flies is materialized from the shipped pack and from the regenerated pack (base + overlay
+ .lab-delete, or a whole tree), and every file is compared byte for byte (symlinks by target).
With --expected the level's EXPECTED is checked against the flown labels and settings.

Exit status: 0 every label equal and (with --expected) no missing, unknown or settings
mismatch and the image record matches; 1 a difference or a mismatch; 2 wrong usage or a
generator that failed or wrote no rows file.
"""

from __future__ import annotations

import argparse
import collections
import difflib
import filecmp
import fnmatch
import functools
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, NamedTuple

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import lab_runs  # noqa: E402
from labkit import matrix  # noqa: E402

LOCAL_KIT = BIN.parent / "kit"
HUB_KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
SKIP_ANYWHERE = matrix.SKIP_ANYWHERE
SKIP_TOP = matrix.SKIP_TOP
DELETE_LIST = matrix.DELETE_LIST
CONTROLS = (matrix.REFERENCE, matrix.STARTER)
SETTING_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(\S+)")


class Row(NamedTuple):
    label: str
    base_label: str
    base: str
    overlays: tuple[str, ...]
    env: str


def parse_tree(spec: str) -> tuple[str, tuple[str, ...]]:
    spec = spec.strip()
    if "base=" not in spec and "overlay=" not in spec:
        if not spec or spec.startswith("/") or ".." in Path(spec).parts:
            raise ValueError(f"bad tree {spec!r}")
        return spec, ()
    base, overlays = "", []
    for item in spec.split():
        key, sep, value = item.partition("=")
        if key == "base" and value and not base:
            base = value
        elif key == "overlay" and value:
            overlays.append(value)
        else:
            raise ValueError(f"tree must be DIR or `base=DIR overlay=DIR`, got {spec!r}")
    if not base:
        raise ValueError(f"tree has an overlay and no base: {spec!r}")
    for rel in (base, *overlays):
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise ValueError(f"tree path must be relative and inside the pack: {rel!r}")
    return base, tuple(overlays)


def read_rows(path: Path) -> list[Row]:
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = raw.split("\t")
        label = fields[0].strip()
        if len(fields) < 2 or not label:
            raise ValueError(f"{path}: need label<TAB>tree[<TAB>environment]")
        base, overlays = parse_tree(fields[1])
        rows.append(Row(label, label.partition("@")[0], base, overlays, fields[2] if len(fields) > 2 else ""))
    return rows


@functools.lru_cache(maxsize=None)
def files_of_tree(root: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for folder, folders, names in os.walk(root):
        here = Path(folder)
        rel_dir = here.relative_to(root)
        folders[:] = [d for d in folders
                      if d not in SKIP_ANYWHERE and not (rel_dir == Path(".") and d in SKIP_TOP)]
        for name in names:
            path = here / name
            if name in SKIP_ANYWHERE or name == DELETE_LIST:
                continue
            out[(rel_dir / name).as_posix()] = path
        for name in list(folders):
            path = here / name
            if path.is_symlink():
                folders.remove(name)
                if name not in SKIP_ANYWHERE:
                    out[(rel_dir / name).as_posix()] = path
    return out


def materialize(pack: Path, base: str, overlays: tuple[str, ...]) -> dict[str, Path]:
    root = pack / base
    if not root.is_dir():
        raise ValueError(f"no tree {base!r} in {pack}")
    files = dict(files_of_tree(root))
    for rel in overlays:
        overlay = pack / rel
        if not overlay.is_dir():
            raise ValueError(f"no overlay {rel!r} in {pack}")
        doomed = overlay / DELETE_LIST
        if doomed.is_file():
            for line in doomed.read_text(encoding="utf-8").splitlines():
                name = line.strip().rstrip("/")
                if not name:
                    continue
                prefix = name + "/"
                for key in [k for k in files if k == name or k.startswith(prefix)]:
                    del files[key]
        files.update(files_of_tree(overlay))
    return files


def same_file(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return a.is_file() and b.is_file() and filecmp.cmp(a, b, shallow=False)


def text_diff(a: Path, b: Path, rel: str) -> list[str]:
    try:
        da, db = a.read_bytes(), b.read_bytes()
    except OSError:
        return []
    if b"\0" in da[:8000] or b"\0" in db[:8000]:
        return []
    try:
        ta, tb = da.decode("utf-8"), db.decode("utf-8")
    except UnicodeDecodeError:
        return []
    lines = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(),
                                      fromfile=f"pack/{rel}", tofile=f"regenerated/{rel}",
                                      lineterm="", n=3))
    return lines[:10]


def compare_trees(pack: Path, shipped: tuple[str, tuple[str, ...]], out: Path,
                  regenerated: tuple[str, tuple[str, ...]], given_globs: list[str]
                  ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    actual = materialize(pack, *shipped)
    expected = materialize(out, *regenerated)
    diffs: list[dict[str, Any]] = []
    given: list[dict[str, Any]] = []
    for rel in sorted(set(actual) | set(expected)):
        a, b = actual.get(rel), expected.get(rel)
        if any(fnmatch.fnmatchcase(rel, pattern) for pattern in given_globs):
            if a is not None and b is not None and same_file(a, b):
                given.append({"path": rel, "status": "equal"})
            elif a is not None and b is not None:
                given.append({"path": rel, "status": "differs"})
            elif a is not None:
                given.append({"path": rel, "status": "differs", "detail": "present only in pack"})
            else:
                given.append({"path": rel, "status": "differs", "detail": "missing in pack"})
            continue
        if a is None:
            diffs.append({"path": rel, "kind": "missing in pack", "diff": []})
        elif b is None:
            diffs.append({"path": rel, "kind": "extra in pack", "diff": []})
        elif not same_file(a, b):
            diffs.append({"path": rel, "kind": "differs", "diff": text_diff(a, b, rel)})
    return diffs, given


def stale_trees(pack: Path, referenced: set[str]) -> list[str]:
    stale = []
    for entry in sorted(pack.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if entry.name == "overlay":
            for child in sorted(entry.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    rel = f"overlay/{child.name}"
                    if rel not in referenced:
                        stale.append(rel)
        elif entry.name not in referenced:
            stale.append(entry.name)
    return stale


def env_settings(env: str) -> frozenset[tuple[str, str]]:
    pairs = []
    for key, value in SETTING_ASSIGNMENT.findall(env):
        if key == "SECTOR_INDEX" or key == "SEED" or key.endswith("_SEED") \
                or key == "PHASE" or key.endswith("_PHASE"):
            pairs.append((key, value.strip("\"'")))
    return frozenset(pairs)


def fmt_settings(settings: frozenset[tuple[str, str]]) -> str:
    return ",".join(f"{k}={v}" for k, v in sorted(settings)) or "-"


def legacy_expected(text: str, level: str) -> matrix.Expected | None:
    """The older GhostTag format `name: kind:checks [KEY=value]` in `[level N]` sections."""
    mutants: dict[str, matrix.Expectation] = {}
    current = ""
    sections: set[str] = set()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        header = re.fullmatch(r"\[level\s+(\S+)\]", line)
        if header:
            current = header[1]
            sections.add(current)
            continue
        match = re.fullmatch(r"([A-Za-z0-9_][A-Za-z0-9._+-]*):\s*(.*)", line)
        if not match:
            return None
        name, rest = match[1], match[2]
        kind = rest.split(":", 1)[0].split()[0] if ":" in rest else ""
        if kind not in ("run", "suite", "build", "survives"):
            return None
        if current == level:
            if name in mutants:
                return None
            mutants[name] = matrix.Expectation(frozenset(), frozenset(), "", "")
    if level not in sections or not mutants:
        return None
    return matrix.Expected(frozenset(), mutants)


def parse_expected_compat(text: str, level: str) -> matrix.Expected:
    has_levels = bool(re.search(r"^[ \t]*\[level\s+\S+\]", text, re.M))
    section = level if has_levels else None
    try:
        return matrix.parse_expected(text, section)
    except matrix.MatrixError as first:
        legacy = legacy_expected(text, level) if has_levels else None
        if legacy is None:
            raise first
        return legacy


def expected_facts(path: Path, level: int, flown: set[str],
                   settings_by_label: dict[str, set[frozenset[tuple[str, str]]]]) -> dict[str, Any]:
    expected = parse_expected_compat(path.read_text(encoding="utf-8"), str(level))
    missing, not_applicable = [], []
    for name, want in sorted(expected.mutants.items()):
        if name not in flown:
            (not_applicable if want.declared == "not-applicable" else missing).append(name)
    unknown = sorted(label for label in flown
                     if label not in expected.mutants and label not in CONTROLS)
    classes: dict[str, list[str]] = collections.defaultdict(list)
    for label in sorted(flown):
        if label in CONTROLS or label not in expected.mutants:
            continue
        classes[expected.mutants[label].declared or ""].append(label)
    setting_problems = []
    for declared, labels in sorted(classes.items()):
        by_label = {label: frozenset(pair for one in settings_by_label.get(label, set()) for pair in one)
                    for label in labels}
        counts = collections.Counter(by_label.values())
        if not counts:
            continue
        common = sorted(counts.items(), key=lambda item: (-item[1], sorted(item[0])))[0][0]
        for label in labels:
            if by_label[label] != common:
                setting_problems.append({"label": label,
                                         "flown": fmt_settings(by_label[label]),
                                         "common": fmt_settings(common),
                                         "class": declared})
    return {"missing": missing, "not_applicable": not_applicable, "unknown": unknown,
            "settings": setting_problems}


def image_revision(image: str, runs_root: Path) -> str | None:
    builds = [b for b in lab_runs.load_builds(runs_root) if b.image == lab_runs.split_image(image)]
    newest = max(builds, key=lambda b: b.created, default=None)
    return newest.revision if newest else None


def main(argv: list[str] | None = None, *, runs_root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--worktree", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--level", type=int, required=True)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--rows", action="append", type=Path, required=True)
    parser.add_argument("--generate", required=True)
    parser.add_argument("--given", action="append", default=[], metavar="GLOB")
    parser.add_argument("--image")
    parser.add_argument("--expected", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        resolved = lab_runs.git(args.worktree, "rev-parse", "--verify", f"{args.commit}^{{commit}}").strip()
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"pack-check: cannot resolve {args.commit} in {args.worktree}: {exc}", file=sys.stderr)
        return 2
    if args.image:
        revision = image_revision(args.image, runs_root or lab_runs.RUNS_ROOT)
        if not revision or not (resolved == revision or resolved.startswith(revision) and len(revision) >= 7):
            print(f"image built from {revision or '<no build record>'}")
            return 1

    try:
        rows_files = args.rows
        # one entry per label AND tree: a label flown from two trees has both compared
        shipped: dict[tuple[str, str, tuple[str, ...]], Row] = {}
        settings_by_label: dict[str, set[frozenset[tuple[str, str]]]] = collections.defaultdict(set)
        referenced: set[str] = set()
        for path in rows_files:
            for row in read_rows(path):
                shipped.setdefault((row.base_label, row.base, row.overlays), row)
                settings_by_label[row.base_label].add(env_settings(row.env))
                referenced.add(row.base)
                referenced.update(row.overlays)
    except (OSError, ValueError) as exc:
        print(f"pack-check: {exc}", file=sys.stderr)
        return 2

    kit = HUB_KIT if HUB_KIT.is_dir() else LOCAL_KIT
    with tempfile.TemporaryDirectory(prefix="pack-check-") as scratch:
        scratch_path = Path(scratch)
        source = scratch_path / "src"
        source.mkdir()
        archived = subprocess.run(["git", "-C", str(args.worktree), "archive", "--format=tar", resolved],
                                  capture_output=True)
        if archived.returncode:
            print(archived.stderr.decode(errors="replace"), file=sys.stderr)
            return 2
        with tarfile.open(fileobj=io.BytesIO(archived.stdout)) as tar:
            tar.extractall(source, filter="data")
        out = scratch_path / "out"
        env = {**os.environ, "PYTHONPATH": str(kit)}
        command = args.generate.replace("{level}", str(args.level)).replace("{out}", shlex.quote(str(out)))
        done = subprocess.run(command, shell=True, cwd=source, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if done.returncode or not (out / "ROWS.tsv").is_file():
            print("\n".join(done.stdout.splitlines()[-20:]))
            return 2
        try:
            regenerated = {row.base_label: row for row in read_rows(out / "ROWS.tsv")}
        except (OSError, ValueError) as exc:
            print(f"pack-check: {exc}", file=sys.stderr)
            return 2

        results: list[dict[str, Any]] = []
        counts = collections.Counter()
        trees_of: collections.Counter[str] = collections.Counter(key[0] for key in shipped)
        for key in sorted(shipped):
            row = shipped[key]
            label = row.base_label
            if trees_of[label] > 1:
                label = f"{label} [{row.base}{''.join(' + ' + o for o in row.overlays)}]"
            if row.base_label not in regenerated:
                results.append({"label": label, "status": "UNKNOWN"})
                counts["unknown"] += 1
                continue
            regen = regenerated[row.base_label]
            try:
                diffs, given = compare_trees(args.pack, (row.base, row.overlays),
                                             out, (regen.base, regen.overlays), args.given)
            except (OSError, ValueError) as exc:
                diffs, given = [{"path": ".", "kind": str(exc), "diff": []}], []
            status = "DIFFERS" if diffs else "EQUAL"
            counts[status.lower()] += 1
            results.append({"label": label, "status": status, "diffs": diffs, "given": given})
        stale = stale_trees(args.pack, referenced) if args.pack.is_dir() else []

    expected = None
    if args.expected:
        try:
            expected = expected_facts(args.expected, args.level, {key[0] for key in shipped}, settings_by_label)
        except (matrix.MatrixError, OSError, UnicodeDecodeError) as exc:
            print(f"pack-check: {exc}", file=sys.stderr)
            return 2

    failed = bool(counts["differs"] or counts["unknown"])
    if expected is not None:
        failed = failed or bool(expected["missing"] or expected["unknown"] or expected["settings"])

    if args.json:
        print(json.dumps({
            "level": args.level, "commit": resolved, "image": args.image,
            "labels": len(shipped), "equal": counts["equal"], "differs": counts["differs"],
            "unknown": counts["unknown"], "results": results, "stale": stale,
            "expected": None if expected is None else {
                "missing": len(expected["missing"]), "missing_names": expected["missing"],
                "not_applicable": len(expected["not_applicable"]),
                "not_applicable_names": expected["not_applicable"],
                "unknown": len(expected["unknown"]), "unknown_names": expected["unknown"],
                "settings": len(expected["settings"]), "settings_names": expected["settings"],
            },
        }))
        return 1 if failed else 0

    for result in results:
        if result["status"] == "UNKNOWN":
            print(f"UNKNOWN {result['label']}")
        elif result["status"] == "EQUAL":
            print(f"EQUAL {result['label']}")
            for item in result["given"]:
                print(f"  given: {item['status']} {item['path']}")
        else:
            names = ", ".join(item["path"] for item in result["diffs"])
            print(f"DIFFERS {result['label']}: {names}")
            for item in result["diffs"]:
                print(f"  {item['path']}: {item['kind']}")
                for line in item["diff"]:
                    print(f"    {line}")
            for item in result["given"]:
                print(f"  given: {item['status']} {item['path']}")
    for tree in stale:
        print(f"STALE {tree}")
    if expected is not None:
        for name in expected["missing"]:
            print(f"EXPECTED-MISSING {name}")
        for name in expected["not_applicable"]:
            print(f"EXPECTED-NOT-APPLICABLE {name}")
        for name in expected["unknown"]:
            print(f"EXPECTED-UNKNOWN {name}")
        for item in expected["settings"]:
            print(f"EXPECTED-SETTINGS {item['label']}: flown {item['flown']}; "
                  f"class '{item['class']}' has {item['common']}")
    e_missing = len(expected["missing"]) if expected is not None else 0
    e_unknown = len(expected["unknown"]) if expected is not None else 0
    e_settings = len(expected["settings"]) if expected is not None else 0
    print(f"labels {len(shipped)}: equal {counts['equal']}, differs {counts['differs']}, "
          f"unknown {counts['unknown']}; expected: missing {e_missing}, unknown {e_unknown}, settings {e_settings}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())