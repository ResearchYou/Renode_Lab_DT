#!/usr/bin/env python3
"""Mutant matrices: build the pack for `lab batch`, and compare its results with EXPECTED.

    python3 -m labkit.matrix prepare --reference reference/firmware --patches trusted/mutations \\
        --setting p0:AQL_PHASE_MS=0 --setting p131:AQL_PHASE_MS=131 --out PACK
    lab batch --image renode-lab/aqualine:aql15 --rows PACK/ROWS.tsv --pack PACK --out RUNS
    python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED RUNS

`prepare` writes PACK/base (the reference), PACK/overlay/<mutant> (only the files the mutant
changes) and PACK/ROWS.tsv with the row label `<mutant>@<setting>` for every mutant and setting.

`compare` prints one line per mutant with its class and exits 0 only when no mutant is a
`mismatch` and none `survives`. EXPECTED and the classes are described in factory/kit/README.md.
"""

from __future__ import annotations

import argparse
import filecmp
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, NamedTuple

HOST_ONLY = "host-only"  # killed at every setting, by the graded host suite and by nothing in the run
RED_TEAM = "red-team"  # firmware that attacks the grader: some check must stop it at every setting
SOLUTION = "solution"  # `name: pass`: somebody's own right solution, which the grader must accept
DECLARED = ("equivalent", "not-required", "not-applicable", HOST_ONLY, RED_TEAM)
HARNESS = "harness"  # firmware that must not build: it tests the harness and is no mutant
CLASSES = ("killed-by-run-check", "host-suite-only", "survives", *DECLARED, SOLUTION, HARNESS, "mismatch")
NO_MUTANT = (HARNESS, RED_TEAM, SOLUTION)
REFERENCE = "reference"
STARTER = "starter"
AGAIN = " again in "  # setting of a second judged run of one row label, in another directory
DELETE_LIST = ".lab-delete"  # read by factory/remote/lab-batch-runner.py
NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]*")
DEFAULT_LABEL = r"(?P<mutant>[^@]+)(?:@(?P<setting>.+))?"
# What `lab` leaves out of an upload; an overlay must not carry it either.
SKIP_ANYWHERE = {"build", ".git", "__pycache__", ".git-credentials", ".netrc"}
SKIP_TOP = {"output", "lab-runs"}


class MatrixError(Exception):
    """A mistake in EXPECTED, the patches or the arguments: nothing was judged."""


# --- EXPECTED -------------------------------------------------------------------------------


class Expectation(NamedTuple):
    always: frozenset[str]
    sometimes: frozenset[str]
    declared: str = ""
    note: str = ""


class Expected(NamedTuple):
    host_suite: frozenset[str]
    mutants: dict[str, Expectation]


def _ids(text: str) -> frozenset[str]:
    if text == "-":
        return frozenset()
    ids = text.split(",")
    if not all(ids):
        raise ValueError(f"empty check id in {text!r} (write - for none)")
    return frozenset(ids)


def _expectation(text: str) -> Expectation:
    solution = re.fullmatch(r"\s*pass(?:\s+note=(.*))?", text)
    if solution:
        return Expectation(frozenset(), frozenset(), SOLUTION, (solution[1] or "").strip())
    fields: dict[str, str] = {}
    text, found, note = f" {text}".partition(" note=")
    if found:
        fields["note"] = note.strip()
    for item in text.split():
        key, sep, value = item.partition("=")
        if not sep or key not in ("always", "sometimes", "class") or key in fields:
            raise ValueError(f"unexpected {item!r}")
        fields[key] = value
    if "always" not in fields or "sometimes" not in fields:
        raise ValueError("needs always= and sometimes= (write - for none)")
    declared = fields.get("class", "")
    if declared and declared not in DECLARED:
        raise ValueError(f"class must be one of {', '.join(DECLARED)}, got {declared!r}")
    always, sometimes = _ids(fields["always"]), _ids(fields["sometimes"])
    if always & sometimes:
        raise ValueError(f"in both always and sometimes: {', '.join(sorted(always & sometimes))}")
    if declared == HOST_ONLY:
        if not always:
            raise ValueError("class=host-only needs the host suite's check in always=")
        if not fields.get("note"):
            raise ValueError("class=host-only needs note=: say why no run can show it")
    elif declared == RED_TEAM:
        if not always | sometimes:
            raise ValueError("class=red-team needs the checks that stop it in always= or sometimes=")
    elif declared and always:
        raise ValueError(f"class={declared} contradicts always={fields['always']}")
    return Expectation(always, sometimes, declared, fields.get("note", ""))


def parse_expected(text: str, level: str | None = None) -> Expected:
    """EXPECTED for one level: the lines before any [level N] section plus that section's."""
    host_suite: frozenset[str] = frozenset()
    mutants: dict[str, Expectation] = {}
    sections: list[str] = []
    seen: set[tuple[str, str]] = set()
    host_only: list[tuple[int, str, frozenset[str]]] = []
    current = ""
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).strip()
        if not line:
            continue
        try:
            section = re.fullmatch(r"\[level\s+(\S+)\]", line)
            if section:
                current = section.group(1)
                if current in sections:
                    raise ValueError(f"second [level {current}] section")
                sections.append(current)
                continue
            name, sep, rest = line.partition(":")
            name = name.strip()
            if not sep or not NAME_RE.fullmatch(name):
                raise ValueError("needs `name: always=... sometimes=...`")
            if (current, name) in seen or ("", name) in seen:
                raise ValueError(f"second line for {name}")
            seen.add((current, name))
            active = current in ("", level)
            if name == "host-suite":
                if active:
                    host_suite = _ids(rest.strip())
                continue
            expectation = _expectation(rest)
            if active:
                mutants[name] = expectation
                if expectation.declared == HOST_ONLY:
                    host_only.append((number, name, expectation.always))
        except ValueError as exc:
            raise MatrixError(f"EXPECTED line {number}: {exc}") from None
    if sections and level is None:
        raise MatrixError(f"EXPECTED has levels {', '.join(sections)}: say which with --level")
    if level is not None and level not in sections:
        raise MatrixError(f"EXPECTED has no [level {level}] section")
    if not mutants:
        raise MatrixError("EXPECTED names no mutant")
    for number, name, always in host_only:
        if not always <= host_suite:
            raise MatrixError(f"EXPECTED line {number}: class=host-only, but always= names "
                              f"{', '.join(sorted(always - host_suite))}, not in the host-suite: line")
    return Expected(host_suite, mutants)


# --- results --------------------------------------------------------------------------------


class Outcome(NamedTuple):
    """One run of one mutant at one setting."""

    failed: frozenset[str] = frozenset()    # every failed check id
    blocking: frozenset[str] = frozenset()  # the failed ids that make the verdict a fail
    known: frozenset[str] = frozenset()     # every check id of the run
    built: bool = True
    unjudged: str = ""                      # why there is no verdict, e.g. "timeout"
    print_: tuple = ()                      # check ids, verdicts and details, to spot equal runs
    off: frozenset[str] = frozenset()       # checks whose stage this run does not have (`stage_off`)


def read_outcome(path: Path | None, table_verdict: str = "") -> Outcome:
    if table_verdict and table_verdict not in ("pass", "fail"):
        return Outcome(unjudged=table_verdict)
    if path is None or not path.is_file():
        return Outcome(unjudged="no results.json")
    try:
        doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        checks = doc["checks"]
        built = (doc.get("build") or {}).get("ok") is not False
        failed = {c["id"] for c in checks if c.get("passed") is False}
        blocking = {c["id"] for c in checks if c.get("passed") is False and c.get("required", True)}
        # "not run" (the run stopped after a red build or host suite) is a verdict, not a void run
        void = doc.get("void") or any(c.get("passed") is None and not c.get("not_run")
                                      for c in checks)
        known = frozenset(c["id"] for c in checks)
        off = frozenset(c["id"] for c in checks if c.get("passed") is None and c.get("stage_off"))
        detail = tuple((c["id"], c.get("passed"), c.get("detail", "")) for c in checks)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return Outcome(unjudged=f"unreadable results.json ({type(exc).__name__})")
    if void:
        return Outcome(unjudged="void")
    if not known:
        return Outcome(unjudged="no checks in results.json")
    return Outcome(frozenset(failed), frozenset(blocking), known, built, "", detail, off)


def _find_results(run: Path) -> Path | None:
    found = sorted(run.rglob("results.json"), key=lambda p: (len(p.parts), str(p)))
    return found[0] if found else None


def read_runs(directory: Path) -> dict[str, Outcome]:
    """Outcome per row label of a `lab batch` output, or per sub-directory of single `lab run`s.

    A batch that was stopped has its ROWS.tsv but no table of its own, only those of the pods that came
    back (p1/, p2/ with --parallel): its other rows are `not-run`, and the pods are no mutants."""
    if not directory.is_dir():
        raise MatrixError(f"no directory {directory}")
    tables = [directory / "table.tsv"] if (directory / "table.tsv").is_file() \
        else sorted(directory.rglob("batch/table.tsv"))
    rows_file = directory / "ROWS.tsv"
    planned = [line.split("\t")[0] for line in rows_file.read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.lstrip().startswith("#")] if rows_file.is_file() else []
    if not tables and not planned:
        runs = {child.name: read_outcome(_find_results(child))
                for child in sorted(directory.iterdir()) if child.is_dir()}
        if not runs:
            raise MatrixError(f"{directory} holds neither a table.tsv nor run directories")
        return runs
    saved = {p.parent.name: p for p in directory.rglob("results.json")
             if p.parent.parent.name == "batch" or p.parent.parent == directory}
    runs = {}
    for table in tables:
        header, *lines = table.read_text(encoding="utf-8").splitlines() or [""]
        if header.split("\t")[:3] != ["label", "exit", "verdict"]:
            raise MatrixError(f"{table} is not a lab batch table")
        for line in lines:
            label, _, verdict = line.split("\t")[:3]
            if label in runs:
                raise MatrixError(f"row {label} is in two tables")
            runs[label] = read_outcome(saved.get(label), verdict)
    return {**{label: Outcome(unjudged="not-run") for label in planned}, **runs}


def collect(directories: Iterable[Path], label_re: str = DEFAULT_LABEL) -> tuple[dict[str, dict[str, Outcome]], list[str]]:
    """{mutant: {setting: outcome}} over all directories, and the labels label_re does not match.

    A label with a setting keeps it: several directories are parts of one pack (a pack split over two
    batches, or p1 and p2 of a parallel one). When two parts hold the same label, a row without a verdict
    gives way to a judged one, and a second judged run is kept beside the first. A label without a
    setting takes the directory's name when there are several directories."""
    try:
        pattern = re.compile(label_re)
    except re.error as exc:
        raise MatrixError(f"--label: {exc}") from None
    if "mutant" not in pattern.groupindex:
        raise MatrixError("--label needs a (?P<mutant>...) group")
    directories = list(directories)
    matrix: dict[str, dict[str, Outcome]] = {}
    ignored = []
    for directory in directories:
        for label, outcome in read_runs(directory).items():
            match = pattern.fullmatch(label)
            if not match:
                ignored.append(label)
                continue
            setting = match.groupdict().get("setting") or ""
            here, parts = directory.resolve().name, len(directories) > 1 and bool(setting)
            if len(directories) > 1 and not setting:
                setting = here
            per_setting = matrix.setdefault(match["mutant"], {})
            if parts and setting in per_setting:
                if outcome.unjudged:
                    continue
                if not per_setting[setting].unjudged:
                    setting += AGAIN + here
                else:
                    del per_setting[setting]
            if setting in per_setting:
                raise MatrixError(f"two runs of {match['mutant']} at setting {setting or '-'}")
            per_setting[setting] = outcome
    return matrix, ignored


# --- compare --------------------------------------------------------------------------------


class Row(NamedTuple):
    mutant: str
    klass: str
    always: frozenset[str]     # failed at every judged setting
    sometimes: frozenset[str]  # failed at some only
    problems: tuple[str, ...]
    note: str = ""


def _at(setting: str) -> str:
    return f" at {setting}" if setting else ""


def classify(name: str, want: Expectation, runs: dict[str, Outcome], settings: list[str],
             host_suite: frozenset[str]) -> Row:
    judged = {s: o for s, o in runs.items() if not o.unjudged}
    sets = [o.failed for o in judged.values()]
    always = frozenset.intersection(*sets) if sets else frozenset()
    sometimes = (frozenset.union(*sets) if sets else frozenset()) - always
    if want.declared == "not-applicable" and not runs:
        return Row(name, "not-applicable", always, sometimes, (), want.note)

    problems = [f"{o.unjudged}{_at(s)}" for s, o in sorted(runs.items()) if o.unjudged]
    problems += [f"not run{_at(s)}" for s in settings if s not in runs] if runs else ["not run"]
    for setting, outcome in sorted(judged.items()):
        # a check whose stage the row does not run (an audit that only the audit row has) did not pass there
        lacking = want.always - outcome.failed - outcome.off
        extra = outcome.failed - want.always - want.sometimes
        if lacking:
            problems.append(f"passed{_at(setting)}: {','.join(sorted(lacking))}")
        if extra:
            problems.append(f"unexpected{_at(setting)}: {','.join(sorted(extra))}")

        if not outcome.built and not outcome.failed & host_suite and "build" not in want.always:
            problems.append(f"did not build{_at(setting)}")

    never = want.always & frozenset.intersection(*(o.off for o in judged.values())) if judged else frozenset()
    if never:
        problems.append(f"no row runs the stage of: {','.join(sorted(never))}")

    # A firmware that was never simulated (build or host suite stopped the run) fails the run
    # checks as a consequence; that says nothing about them.
    run_kill = [bool(o.blocking - host_suite - {"build"}) and o.built for o in judged.values()]
    any_kill = [bool(o.blocking) for o in judged.values()]
    if judged and all(run_kill):
        klass = "killed-by-run-check"
    elif judged and all(any_kill):
        klass = "host-suite-only"
    else:
        klass = "survives"
    if klass == "host-suite-only" and want.always == {"build"} and not want.sometimes and not want.declared:
        klass = HARNESS
    if want.declared == HOST_ONLY:
        if klass == "host-suite-only":
            klass = HOST_ONLY
        elif judged:
            problems.append(f"declared host-only, but it is {klass}")
    elif want.declared == RED_TEAM:
        through = [s for s, o in sorted(judged.items()) if o.built and not o.blocking]
        if through:
            problems.append(f"red-team firmware passes{_at(', '.join(filter(None, through)))}")
        klass = RED_TEAM
    elif want.declared:
        if klass != "survives":
            problems.append(f"declared {want.declared}, but it is {klass}")
        elif want.declared == "equivalent" and any(any_kill):
            problems.append("declared equivalent, but it fails at some setting")
        else:
            klass = want.declared
    return Row(name, "mismatch" if problems else klass, always, sometimes, tuple(problems), want.note)


class Comparison(NamedTuple):
    rows: list[Row]
    problems: list[str]
    warnings: list[str]

    @property
    def counts(self) -> dict[str, int]:
        counted = Counter(row.klass for row in self.rows)
        return {klass: counted[klass] for klass in CLASSES}

    @property
    def ok(self) -> bool:
        counts = self.counts
        return not (self.problems or counts["mismatch"] or counts["survives"])


def compare(expected: Expected, matrix: dict[str, dict[str, Outcome]]) -> Comparison:
    # Attacks and solutions are tried at settings of their own; a mutant needs every setting of the mutants.
    others = {name for name, want in expected.mutants.items() if want.declared in NO_MUTANT}
    settings = sorted({s for name, runs in matrix.items() if name in expected.mutants and name not in others for s in runs
                       if AGAIN not in s})
    rows = [classify(name, want, matrix.get(name, {}), [] if name in others else settings, expected.host_suite)
            for name, want in expected.mutants.items()]
    problems, warnings = [], []

    reference = matrix.get(REFERENCE, {})
    if REFERENCE not in expected.mutants:
        if not reference:
            warnings.append("no reference run: a check that fails everything would look like a kill")
        for setting, outcome in sorted(reference.items()):
            if outcome.unjudged or outcome.blocking:
                problems.append(f"the reference does not pass{_at(setting)}: "
                                f"{outcome.unjudged or ','.join(sorted(outcome.blocking))}")
    for name in sorted(set(matrix) - set(expected.mutants) - {REFERENCE, STARTER}):
        problems.append(f"{name} has runs and no line in EXPECTED")

    known = frozenset().union(*(o.known for runs in matrix.values() for o in runs.values()))
    if known:
        # A misspelt host-suite id would turn host-suite kills into run-check kills.
        for ident in sorted(expected.host_suite - known):
            problems.append(f"host-suite id {ident} is not a check of any run")
        for name, want in expected.mutants.items():
            for ident in sorted(want.sometimes - known):
                problems.append(f"{name}: sometimes id {ident} is not a check of any run")

    # The same details as the starter, not only the same ids: the mutant probably never ran.
    starter = {o.print_ for o in matrix.get(STARTER, {}).values() if not o.unjudged}
    for name in expected.mutants:
        same = [s for s, o in sorted(matrix.get(name, {}).items()) if not o.unjudged and o.print_ in starter]
        if same and name != STARTER:
            warnings.append(f"{name} gives the starter's results to the letter{_at(same[0])}: "
                            "check that its firmware was run")
    return Comparison(rows, problems, warnings)


def render(result: Comparison) -> str:
    def ids(values: frozenset[str]) -> str:
        return ",".join(sorted(values)) or "-"

    lines = []
    for row in result.rows:
        line = f"{row.mutant}: {row.klass} always={ids(row.always)} sometimes={ids(row.sometimes)}"
        if row.problems:
            line += f" ({'; '.join(row.problems)})"
        elif row.note:
            line += f" note={row.note}"
        lines.append(line)
    lines += [f"WARNING {text}" for text in result.warnings]
    lines += [f"PROBLEM {text}" for text in result.problems]
    counts = " ".join(f"{klass}={count}" for klass, count in result.counts.items())
    lines.append(f"MATRIX mutants={len(result.rows) - sum(result.counts[k] for k in NO_MUTANT)} {counts} {'OK' if result.ok else 'NOT OK'}")
    return "\n".join(lines)


# --- prepare --------------------------------------------------------------------------------


def _ignore(top: Path):
    def ignore(directory: str, names: list[str]) -> set[str]:
        skip = SKIP_ANYWHERE | (SKIP_TOP if Path(directory) == top else set())
        return skip & set(names)
    return ignore


def _copy(source: Path, target: Path) -> None:
    if not source.is_dir():
        raise MatrixError(f"no directory {source}")
    shutil.copytree(source, target, symlinks=True, ignore=_ignore(source))


def _files(tree: Path) -> set[str]:
    return {str((Path(d) / name).relative_to(tree))
            for d, dirs, files in os.walk(tree)
            for name in files + [x for x in dirs if (Path(d) / x).is_symlink()]}


def _same(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return filecmp.cmp(a, b, shallow=False) and (a.stat().st_mode & 0o111) == (b.stat().st_mode & 0o111)


def write_overlay(base: Path, tree: Path, overlay: Path) -> int:
    """Put what turns base into tree in overlay; returns the number of files that differ."""
    old, new = _files(base), _files(tree)
    changed = sorted(f for f in new if f not in old or not _same(base / f, tree / f))
    gone = sorted(old - new)
    overlay.mkdir(parents=True)
    for rel in changed:
        (overlay / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tree / rel, overlay / rel, follow_symlinks=False)
    if gone:
        (overlay / DELETE_LIST).write_text("\n".join(gone) + "\n")
    return len(changed) + len(gone)


def apply_patch(tree: Path, patch: Path, strip: int) -> None:
    # `git apply` refuses fuzz; the ceiling keeps it from taking an enclosing repository's root
    # as the base, where it would skip every file and still succeed.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CEILING_DIRECTORIES"] = str(tree.resolve().parent)
    done = subprocess.run(["git", "apply", f"-p{strip}", str(patch.resolve())],
                          cwd=tree, env=env, capture_output=True, text=True)
    if done.returncode:
        raise MatrixError(f"{patch.name} does not apply: {done.stderr.strip()}")


def parse_setting(text: str) -> tuple[str, str]:
    name, sep, env = text.partition(":")
    if not sep or not NAME_RE.fullmatch(name) or not all("=" in item for item in env.split()):
        raise MatrixError(f"--setting must be NAME:K=V[ K=V...], got {text!r}")
    return name, env


def _pairs(items: Iterable[str], option: str) -> list[tuple[str, Path]]:
    pairs = []
    for item in items:
        name, sep, path = item.partition("=")
        if not sep or not name or not path:
            raise MatrixError(f"{option} must be NAME=DIR, got {item!r}")
        pairs.append((name, Path(path)))
    return pairs


def prepare(reference: Path, patches: Path | None, out: Path, settings: Iterable[str], *, strip: int = 1,
            only: Iterable[str] = (), trees: Iterable[str] = (), bases: Iterable[str] = ()) -> int:
    """Write the pack; returns the number of rows."""
    if out.exists() and any(out.iterdir()):
        raise MatrixError(f"{out} is not empty")
    parsed = [parse_setting(s) for s in settings]
    if len({name for name, _ in parsed}) != len(parsed):
        raise MatrixError("two settings have the same name")
    out.mkdir(parents=True, exist_ok=True)
    _copy(reference, out / "base")
    other_bases = []
    for index, (glob, source) in enumerate(_pairs(bases, "--base"), 1):
        _copy(source, out / f"base{index}")
        other_bases.append((glob, f"base{index}"))

    wanted = set(only)
    row_trees: dict[str, str] = {REFERENCE: "base"}
    sources: list[tuple[str, Path]] = [(p.stem, p) for p in sorted(patches.glob("*.patch"))] if patches else []
    if patches and not sources:
        raise MatrixError(f"no *.patch in {patches}")
    sources += _pairs(trees, "--tree")
    unknown = wanted - {name for name, _ in sources}
    if unknown:
        raise MatrixError(f"--only names no mutant: {', '.join(sorted(unknown))}")
    with tempfile.TemporaryDirectory(prefix="labkit-matrix-") as scratch:
        for name, source in sources:
            if wanted and name not in wanted:
                continue
            if name in row_trees or not NAME_RE.fullmatch(name):
                raise MatrixError(f"mutant name {name!r} is taken or not usable as a label")
            tree = Path(scratch) / name
            base = "base"
            if source.is_dir():
                _copy(source, tree)
            else:
                base = next((b for glob, b in other_bases if fnmatch.fnmatchcase(name, glob)), "base")
                shutil.copytree(out / base, tree, symlinks=True)
                apply_patch(tree, source, strip)
            if not write_overlay(out / base, tree, out / "overlay" / name):
                raise MatrixError(f"{name} changes nothing in its base")
            row_trees[name] = f"base={base} overlay=overlay/{name}"
    lines = ["# label\ttree\tenvironment"]
    for setting, env in parsed or [("", "")]:
        for name, tree in row_trees.items():
            lines.append("\t".join((f"{name}@{setting}" if setting else name, tree, env)))
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n")
    return len(lines) - 1


# --- command line ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m labkit.matrix", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="reference + patches -> pack and ROWS.tsv for `lab batch`")
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--patches", type=Path, help="directory of *.patch, one mutant each")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--setting", action="append", default=[], metavar="NAME:K=V[ K=V]",
                   help="run every mutant with this environment (repeat for more seeds or phases)")
    p.add_argument("--strip", type=int, default=1, help="path components to strip from the patches (default 1)")
    p.add_argument("--only", action="append", default=[], metavar="MUTANT", help="only these mutants (repeat)")
    p.add_argument("--tree", action="append", default=[], metavar="NAME=DIR",
                   help="also a whole firmware tree, e.g. starter=firmware (repeat)")
    p.add_argument("--base", action="append", default=[], metavar="GLOB=DIR",
                   help="patches whose name matches GLOB apply to DIR instead of the reference (repeat)")
    c = sub.add_parser("compare", help="results + EXPECTED -> class per mutant")
    c.add_argument("--expected", type=Path, required=True)
    c.add_argument("--level", help="the [level N] section of EXPECTED to use")
    c.add_argument("--label", default=DEFAULT_LABEL, metavar="REGEX",
                   help="how a row label gives (?P<mutant>) and (?P<setting>); others are ignored "
                        "(default: MUTANT@SETTING)")
    c.add_argument("runs", type=Path, nargs="+",
                   help="`lab batch` output directories (parts of one pack may be named together), or "
                        "directories of single `lab run` outputs")
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            count = prepare(args.reference, args.patches, args.out, args.setting, strip=args.strip,
                            only=args.only, trees=args.tree, bases=args.base)
            print(f"{count} rows in {args.out / 'ROWS.tsv'}")
            return 0
        expected = parse_expected(args.expected.read_text(encoding="utf-8"), args.level)
        matrix, ignored = collect(args.runs, args.label)
    except (MatrixError, OSError, UnicodeDecodeError) as exc:
        print(f"labkit.matrix: {exc}", file=sys.stderr)
        return 2
    result = compare(expected, matrix)
    if ignored:
        print(f"ignored (label does not match): {', '.join(ignored)}")
    print(render(result))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
