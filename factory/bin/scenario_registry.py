"""Facts about every scenario, read from its HEAD commit and the persona summaries.

Used by ``factory/bin/registry`` (writes registry.json and REGISTRY.md) and
``factory/bin/gate`` (judges the facts). Scenario worktrees are only read: the tree is taken
with ``git archive`` of the resolved HEAD, so uncommitted work of whoever sits in the
worktree is neither seen nor disturbed.

Where a fact cannot be read the value is ``None`` or the line is counted as unparsed; nothing
is guessed.
"""

from __future__ import annotations

import io
import json
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

FACTORY = Path(__file__).resolve().parents[1]
VENV_PYTHON = Path.home() / "lab-sessions/venv/bin/python"

try:
    import yaml
except ImportError:  # the host python has no yaml; the persona venv does
    if VENV_PYTHON.exists() and Path(sys.executable) != VENV_PYTHON and Path(sys.argv[0]).is_file():
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])
    raise

sys.path.insert(0, str(FACTORY / "personas"))
import pace  # noqa: E402
import round_table  # noqa: E402

SCHEMA = "lab.registry/1"
# Only these parts of a scenario tree are unpacked (the root has files nobody should copy).
TREE_PARTS = ("scenario.yaml", "docs", "docker", "firmware", "harness", "reference", "tests", "trusted",
              "margins.json", "levels", ".dockerignore")
SOURCE_SUFFIXES = (".py", ".sh")
# Checks that say nothing about a run in Renode: the compiler and the host suites.
HOST_CHECK = re.compile(r"^(build|native-(tests|suite)|.*_suite)$")
CONTROL_ROWS = ("reference", "starter")
# A mutant no run check kills on every setting is excused only by one of these classes.
# "suite": the row itself names the host suite as the judge (GhostTag's attacks on that suite).
EXCUSED = ("equivalent", "not_required", "suite")


# ---------------------------------------------------------------- trees

def git(worktree: Path, *args: str) -> bytes:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["git", "-C", str(worktree), *args], check=True, capture_output=True, env=env).stdout


def export_head(worktree: Path, dest: Path) -> dict[str, str]:
    """Unpack the wanted parts of HEAD into ``dest``; returns branch and commit."""
    commit = git(worktree, "rev-parse", "HEAD").decode().strip()
    branch = git(worktree, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    with tarfile.open(fileobj=io.BytesIO(git(worktree, "archive", "--format=tar", commit))) as tar:
        for member in tar.getmembers():
            top = member.name.split("/")[0]
            if top in TREE_PARTS or top.startswith("firmware"):
                tar.extract(member, dest, filter="data")
    return {"branch": branch, "commit": commit}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def files_under(root: Path, *tops: str) -> list[Path]:
    return sorted(p for top in tops for p in (root / top).rglob("*") if p.is_file())


# ---------------------------------------------------------------- manifest and size

def manifest_facts(tree: Path) -> dict[str, Any]:
    path = tree / "scenario.yaml"
    if not path.is_file():
        return {"present": False, "id": None, "levels": [], "checks": None, "check_variants": {}, "baseline": None}
    doc = yaml.safe_load(read(path)) or {}
    baseline = doc.get("baseline")
    if isinstance(baseline, dict):
        baseline = {str(level): ids for level, ids in baseline.items()}
    return {
        "present": True,
        "id": doc.get("id"),
        "levels": sorted(str(level) for level in doc.get("levels") or {}),
        "checks": doc.get("checks"),
        "check_variants": {key: ids for key, ids in doc.items() if key.startswith("checks_")},
        "baseline": baseline,
    }


def reference_dir(tree: Path) -> Path | None:
    """The reference tree that answers ``firmware/``: it shares file names with the starter."""
    starter = pace._files(tree / "firmware")
    if not (tree / "reference").is_dir():
        return None
    candidates = sorted(p for p in (tree / "reference").iterdir() if p.is_dir())
    shared = [(len(starter & pace._files(p)), p.name == "firmware", p) for p in candidates]
    shared = [entry for entry in shared if entry[0]]
    return max(shared, key=lambda entry: (entry[1], entry[0]))[2] if shared else None


def given_files(tree: Path, level: str) -> dict[str, str]:
    """Starter files the Dockerfile replaces with reference files at ``level``: {starter: source}."""
    text = read(tree / "docker/Dockerfile")
    staged = {dest: src for src, dest in re.findall(r"^COPY (reference/\S+) (/\S+)$", text, re.M)}
    branch = re.search(rf"^[^\n]*?\b{re.escape(level)}\)(.*?);;", text, re.M | re.S)
    if not branch:
        return {}
    copies = re.findall(r"\bcp (/\S+) /workspace/firmware/(\S+)", branch.group(1))
    return {dest: staged[src] for src, dest in copies if src in staged}


def starter_dir(tree: Path, level: str | None, scratch: Path) -> tuple[Path, str]:
    """The starter tree of a level and how it was found."""
    if level is None:
        return tree / "firmware", "firmware"
    for name in (f"firmware-l{level}", f"firmware_l{level}"):
        if (tree / name).is_dir():
            return tree / name, name
    replaced = tree / "levels" / level / "firmware"
    if replaced.is_dir():
        files = {name: replaced / name for name in pace._files(replaced)}
        return (overlay(tree / "firmware", files, scratch / f"starter-l{level}"),
                f"firmware with levels/{level}/firmware")
    given = given_files(tree, level)
    if not given:
        return tree / "firmware", "firmware"
    return (overlay(tree / "firmware", {name: tree / source for name, source in given.items()},
                    scratch / f"starter-l{level}"), "firmware with " + ", ".join(sorted(given)) + " given")


def overlay(base: Path, files: dict[str, Path], dest: Path) -> Path:
    """A copy of ``base`` with some files added or replaced."""
    for name, source in {**{name: base / name for name in pace._files(base)}, **files}.items():
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_bytes(source.read_bytes())
    return dest


def level_reference(tree: Path, level: str | None, reference: Path, scratch: Path) -> tuple[Path, str] | None:
    """A reference tree of this level alone: a whole tree, or the files that differ."""
    if level is None:
        return None
    for name in (f"firmware-l{level}", f"firmware_l{level}"):
        if (tree / "reference" / name).is_dir():
            return tree / "reference" / name, f"reference/{name}"
    own = tree / "reference" / f"level{level}"
    if not own.is_dir():
        return None
    files = {name: own / name for name in pace._files(own)}
    return (overlay(reference, files, scratch / f"reference-l{level}"),
            f"{reference.relative_to(tree).as_posix()} with reference/level{level}")


def is_next_step(later: dict[str, int], earlier: dict[str, int]) -> bool:
    """Whether a level's starter is the reference of the level before it.

    Both arguments are typed lines per file up to the final reference. The later starter is the
    earlier one plus finished work: less is open in total and more in no file. Levels that open
    different modules of one tree are not steps of each other.
    """
    return sum(later.values()) < sum(earlier.values()) and all(n <= earlier.get(f, 0) for f, n in later.items())


def size_facts(tree: Path, levels: list[str], scratch: Path) -> list[dict[str, Any]]:
    """Typed lines per level, from its own starter to its own reference.

    A level's reference is its own tree under ``reference/``, else the next level's starter when
    that contains this level's solution, else the reference of the whole task. Files under ``tests/``
    are not part of the task and counted apart.
    """
    reference = reference_dir(tree)
    if reference is None:
        note = "no reference tree shares a file name with firmware/: no starter for this task yet"
        return [{"level": level, "typed": None, "files": {}, "test_lines": 0, "starter": None, "reference": None,
                 "note": note} for level in levels or [None]]
    starters = [starter_dir(tree, level, scratch) for level in levels or [None]]
    to_end = [task_lines(pace.typed_lines_by_file(start, reference)) for start, _ in starters]
    out = []
    for i, level in enumerate(levels or [None]):
        start, start_name = starters[i]
        goal, goal_name, note = reference, reference.relative_to(tree).as_posix(), None
        own = level_reference(tree, level, reference, scratch)
        if own:
            goal, goal_name = own
        elif i + 1 < len(starters) and is_next_step(to_end[i + 1], to_end[i]):
            goal, goal_name = starters[i + 1]
            note = f"its reference is the starter of level {levels[i + 1]}, whose open stubs count too"
        elif [name for _, name in starters].count(start_name) > 1:
            note = "levels share this starter and reference: an upper bound for the lower level"
        typed = pace.typed_lines_by_file(start, goal)
        files = task_lines(typed)
        out.append({"level": level, "typed": sum(files.values()), "files": files,
                    "test_lines": sum(typed.values()) - sum(files.values()), "starter": start_name,
                    "reference": goal_name, "note": note})
    return out


def task_lines(typed: dict[str, int]) -> dict[str, int]:
    return {name: n for name, n in typed.items() if not name.startswith("tests/")}


def hint_count(tree: Path) -> int | None:
    text = read(tree / "docs/hints.md")
    if not text:
        return None
    headed = set(re.findall(r"^#+ *Hint (\d+)\b", text, re.M))
    return len(headed or set(re.findall(r"^(\d+)\. ", text, re.M)))


# ---------------------------------------------------------------- mutants

def split_ids(text: str, known: list[str] | None) -> list[str] | None:
    """Check ids of a list, ``[]`` for none, ``None`` when a word is not a check id."""
    text = re.sub(r"\([^)]*\)", " ", text).replace("`", " ").strip()
    if text in ("", "-", "none"):
        return []
    ids = [word for word in re.split(r"[\s,]+", text) if word]
    if not all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", word) for word in ids):
        return None
    return ids if known is None or set(ids) <= set(known) else None


def mutant_row(name: str, level: str | None, always: list[str], sometimes: list[str], cls: str | None = None,
               not_run: bool = False) -> dict[str, Any]:
    run_checks = [i for i in always if not HOST_CHECK.match(i)]
    if cls == "not_applicable":
        verdict = "not_applicable"
    elif run_checks:
        verdict = "killed"
    elif not_run:
        verdict = "not_run"
    elif sometimes:
        verdict = "sometimes"
    elif always:
        verdict = "host_only"
    else:
        verdict = "survives"
    return {"name": name, "level": level, "always": always, "sometimes": sometimes, "class": cls, "verdict": verdict}


def parse_line(line: str, known: list[str] | None) -> dict[str, Any] | None:
    """One EXPECTED line in any of the five line formats, ``None`` if it fits none of them."""
    # [L2 ]name: always=a,b sometimes=- [class=equivalent]   (AquaLine, VoltChain, UnderDeck, PressGuard)
    m = re.fullmatch(r"(?:L(\d) )?([\w.-]+): always=(\S+) sometimes=(\S*)(?: class=(\w+))?", line)
    if m:
        always, sometimes = split_ids(m[3], known), split_ids(m[4], known)
        return None if always is None or sometimes is None else mutant_row(m[2], m[1], always, sometimes, m[5])
    # L1 name: not-applicable   /   name L1: not applicable (...)
    m = re.fullmatch(r"L(\d) ([\w.-]+): not.applicable.*", line)
    if m:
        return mutant_row(m[2], m[1], [], [], "not_applicable")
    m = re.fullmatch(r"([\w.-]+) L(\d): not.applicable.*", line)
    if m:
        return mutant_row(m[1], m[2], [], [], "not_applicable")
    # name L2 FAIL: a b [sometimes: c (why)]   (HALO, VanGate)
    m = re.fullmatch(r"([\w.-]+) L(\d) FAIL: *(.*?)(?: *sometimes: *(.*))?", line)
    if m:
        always, sometimes = split_ids(m[3], known), split_ids(m[4] or "", known)
        return None if always is None or sometimes is None else mutant_row(m[1], m[2], always, sometimes)
    m = re.fullmatch(r"([\w.-]+) L(\d) SURVIVES(?: \((\w+)\))?.*", line)
    if m:
        return mutant_row(m[1], m[2], [], [], m[3])
    # name: kind:id[,id]   (GhostTag; kind "suite" names the host suite as the judge)
    m = re.fullmatch(r"([\w.-]+): ([a-z]+):(\S+)", line)
    if m:
        always = split_ids(m[3], known)
        return None if always is None else mutant_row(m[1], None, always, [], "suite" if m[2] == "suite" else None)
    # name a,b   (YubiKey)
    m = re.fullmatch(r"([\w.-]+) (\S+)", line)
    if m and known:
        always = split_ids(m[2], known)
        return None if always is None else mutant_row(m[1], None, always, [])
    return None


def table_rows(text: str) -> list[dict[str, str]]:
    """Rows of every Markdown table as {lower-case header: cell}."""
    rows, header, previous = [], None, None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            header = previous = None
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells) and previous:
            header = [cell.lower() for cell in previous]
        elif header:
            rows.append(dict(zip(header, cells)))
        previous = cells
    return rows


def parse_markdown(text: str, known: list[str] | None) -> tuple[list[dict[str, Any]], int]:
    """A Markdown matrix with a `mutant` column and one `failed: <setting>` column per setting (SkyPatch).

    The failed columns are measurements; a check counts as always failed when every setting lists it.
    """
    rows, unparsed = [], 0
    for cells in table_rows(text):
        if "mutant" not in cells:
            continue
        failed = [value for key, value in cells.items() if key.startswith("failed")]
        verdicts = " ".join(value for key, value in cells.items() if key.startswith("verdict"))
        name = cells["mutant"].strip("`")
        cls = "equivalent" if re.search(r"\bequivalent\b", verdicts) else None
        if any(value.startswith("not run") for value in failed):
            rows.append(mutant_row(name, None, [], [], cls, not_run=True))
            continue
        ids = [split_ids(value, known) for value in failed]
        if not ids or any(value is None for value in ids):
            unparsed += 1
            continue
        always = [i for i in ids[0] if all(i in other for other in ids)]
        sometimes = sorted({i for other in ids for i in other} - set(always))
        rows.append(mutant_row(name, None, always, sometimes, cls))
    return rows, unparsed


def mutant_facts(tree: Path, known: list[str] | None, levels: list[str]) -> dict[str, Any]:
    everything = files_under(tree, "trusted", "tests")
    folders = [p for p in everything if p.parent.name in ("mutations", "mutants")]
    patches = [p for p in folders if p.suffix == ".patch"]
    expected = [p for p in folders if re.fullmatch(r"EXPECTED(_L\d)?(\.md)?", p.name)]
    suffixed = {p.stem[-1] for p in expected if "_L" in p.name}
    rows: list[dict[str, Any]] = []
    unparsed: list[str] = []
    for path in expected:
        level = path.stem[-1] if "_L" in path.name else None
        if level is None and suffixed and len(set(levels) - suffixed) == 1:
            level = (set(levels) - suffixed).pop()  # EXPECTED next to EXPECTED_L1 is the other level
        if path.suffix == ".md":
            found, bad = parse_markdown(read(path), known)
            unparsed += [f"{path.name}: table row"] * bad
        else:
            lines = [line.strip() for line in read(path).splitlines()]
            lines = [line for line in lines if line and not line.startswith("#")]
            parsed = [(line, parse_line(line, known)) for line in lines]
            found = [row for _, row in parsed if row]
            unparsed += [f"{path.name}: {line[:80]}" for line, row in parsed if not row]
        rows += [{**row, "level": row["level"] or level} for row in found if row["name"] not in CONTROL_ROWS]
    split = [p.stem for p in patches if re.search(r"^\+.*__(arm__|ARM_ARCH)", read(p), re.M)]
    names = {row["name"] for row in rows}
    patch_names = {p.stem for p in patches}
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        per_level = counts.setdefault(row["level"] or "all", {})
        per_level[row["verdict"]] = per_level.get(row["verdict"], 0) + 1
    return {
        "expected_files": [p.relative_to(tree).as_posix() for p in expected],
        "patches": len(patches),
        "mutants": len(names),
        "counts": counts,
        "classes": {cls: sorted({r["name"] for r in rows if r["class"] == cls})
                    for cls in sorted({r["class"] for r in rows if r["class"]} - {"not_applicable"})},
        "unexcused": [{k: r[k] for k in ("name", "level", "verdict", "class")} for r in rows
                      if r["verdict"] not in ("killed", "not_applicable") and r["class"] not in EXCUSED],
        "unparsed": unparsed,
        "patches_without_row": sorted(patch_names - names) if expected else [],
        "split_patches": sorted(split),
    }


# ---------------------------------------------------------------- evidence table, void runs, margins

def evidence_facts(tree: Path, checks: list[str] | None) -> dict[str, Any]:
    """The table "check, evidence source, can the participant write it"."""
    near = None
    for path in sorted((tree / "docs").glob("*.md")):
        for header in re.findall(r"^(\|.*\|)[ \t]*\n\|[ :|-]+\|[ \t]*$", read(path), re.M):
            cells = [cell.strip() for cell in header.strip("|").split("|")]
            source = [c for c in cells if re.search(r"evidence|\bsource\b", c, re.I)]
            writes = [c for c in cells if re.search(r"\bwrit(e|es|able)\b|\bforge|\balter", c, re.I)]
            if source and [c for c in writes if c not in source[:1]]:
                if path.name in ("INSTRUCTOR.md", "SCENARIO.md"):
                    table = " ".join(" ".join(row.values()) for row in table_rows(read(path))
                                     if set(c.lower() for c in cells) <= set(row))
                    missing = [c for c in checks or [] if not re.search(rf"(?<![\w-]){re.escape(c)}(?![\w-])", table)]
                    return {"file": f"docs/{path.name}", "header": header, "checks_missing": missing}
                near = near or f"docs/{path.name} has it, but the contract asks for INSTRUCTOR.md or SCENARIO.md"
            elif source and re.search(r"evidence", header, re.I):
                near = near or (f"docs/{path.name} has a table with an evidence column but no column saying "
                                "whether the participant can write it")
    return {"file": None, "header": None, "checks_missing": [], "near": near}


def harness_lines(tree: Path) -> list[tuple[str, str]]:
    """(``file:line``, text) of the harness's own source: no tests, no labkit, no comments."""
    out = []
    for path in files_under(tree, "trusted", "harness", "docker"):
        rel = path.relative_to(tree)
        if path.suffix in SOURCE_SUFFIXES and not {"tests", "labkit"} & set(rel.parts):
            out += [(f"{rel.as_posix()}:{number}", line) for number, line in enumerate(read(path).splitlines(), 1)
                    if not line.lstrip().startswith("#")]
    return out


def void_facts(tree: Path) -> dict[str, Any]:
    kit = None
    for path in files_under(tree, "trusted", "harness", "docker"):
        if path.name == "__init__.py" and path.parent.name == "labkit":
            found = re.search(r'__version__ = "([^"]+)"', read(path))
            kit = found[1] if found else None
    base = re.findall(r"renode-lab/base:[\w.-]+", read(tree / "docker/Dockerfile"))
    named = re.search(r"-kit(\d+\.\d+\.\d+)$", base[0]) if base else None
    return {"calls": [where for where, line in harness_lines(tree) if re.search(r"\.infrastructure_error\(", line)],
            "kit_version": kit or (named[1] if named else None),
            "kit_from": "the tree" if kit else "the base image tag" if named else None,
            "base_image": base[0] if base else None}


# ---------------------------------------------------------------- participant code, end of the run

SANDBOX_USE = re.compile(r"labkit\.sandbox|from labkit import .*\bsandbox\b")
COMPLETION_USE = re.compile(r"labkit\.completion|from labkit import .*\bcompletion\b")
BUILD_COMMAND = re.compile(r"(?:^|[\s;&|(\"'])(?:west[\"']?,? +[\"']?build|cmake [^|]*-[BSG]|cmake --build|make -|ninja )"
                           r"|\$\{?WEST\w*\}?[\"']? +build")
OTHER_USER = re.compile(r"\b(setpriv|runuser|gosu|su -|sudo -u)\b")
RENODE_START = re.compile(r"\brenode --|run_renode\(|labkit\.resc run")


def copied_mutants(tree: Path) -> list[str]:
    """Dockerfile lines that copy a directory of mutants into the image and leave it there."""
    text = read(tree / "docker/Dockerfile")
    folders = {p.parent.relative_to(tree).as_posix() for p in files_under(tree, "trusted", "tests")
               if p.parent.name in ("mutations", "mutants")}
    if re.search(r"\brm -[rf]+ [^\n]*(mutations|mutants)", text):
        return []
    ignored = [line.strip().strip("/") for line in read(tree / ".dockerignore").splitlines()
               if line.strip() and not line.startswith(("#", "!"))]
    folders = {folder for folder in folders if not any(
        f"{folder}/".startswith(f"{rule}/") or fnmatch(f"{folder}/x.patch", rule)
        or (rule.startswith("**/") and fnmatch(folder, f"*{rule[2:]}")) for rule in ignored)}
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        found = re.match(r"COPY +(?!--from)(?:--\S+ +)*(.+) +\S+$", line)
        for source in found[1].split() if found else []:
            source = source.removeprefix("./").rstrip("/")
            if any(source == "." or f"{folder}/".startswith(f"{source}/") for folder in folders):
                out.append(f"docker/Dockerfile:{number}")
    return out


def run_facts(tree: Path) -> dict[str, Any]:
    """How the entrypoint treats the participant's code and the end of the run."""
    lines = harness_lines(tree)

    def places(pattern: re.Pattern[str]) -> list[str]:
        return [where for where, line in lines if pattern.search(line)]

    return {"sandbox": places(SANDBOX_USE), "other_user": places(OTHER_USER), "builds": places(BUILD_COMMAND),
            "mutants_in_image": copied_mutants(tree), "completion": places(COMPLETION_USE),
            "renode_starts": places(RENODE_START)}


def margin_facts(tree: Path) -> dict[str, Any]:
    """``margins.json`` as SCENARIO_CONTRACT.md specifies it, or that docs/MARGINS.md exists."""
    found = [p for p in [tree / "margins.json", *files_under(tree, "docs", "trusted", "tests")]
             if p.name == "margins.json" and p.is_file()]
    if found:
        rel = found[0].relative_to(tree).as_posix()
        try:
            doc = json.loads(read(found[0]))
        except json.JSONDecodeError as exc:
            return {"file": rel, "doc": None, "error": f"not JSON: {exc}"}
        return {"file": rel, "doc": doc, "error": None}
    if (tree / "docs/MARGINS.md").is_file():
        return {"file": "docs/MARGINS.md", "doc": None, "error": "prose only: no margins.json to check"}
    return {"file": None, "doc": None, "error": None}


# ---------------------------------------------------------------- persona rounds

def judged_runs(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Runs that gave a verdict: an infrastructure failure is not the participant's run."""
    return [run for run in summary.get("runs") or []
            if isinstance(run, dict) and not run.get("infra_error") and not run.get("void")]


def numbers(values: list[Any]) -> list[float]:
    return [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]


def round_facts(tag: str, docs: list[dict[str, Any]]) -> dict[str, Any]:
    minutes = numbers([doc.get("minutes_at_pass") for doc in docs])
    sus = numbers([doc.get("sus") for doc in docs])
    rejected = numbers([doc.get("blocks_rejected") for doc in docs])
    level = re.search(r"-l(\d)$", tag)
    first = [doc for doc in docs if judged_runs(doc)[:1] and judged_runs(doc)[0].get("passed")]
    return {
        "tag": tag,
        "level": level[1] if level else None,
        "last_started": max(doc["session_id"].rsplit("--", 1)[-1] for doc in docs),
        "sessions": len(docs),
        "personas": len({(doc.get("persona") or {}).get("id") for doc in docs}),
        "passed": sum(bool(doc.get("passed")) for doc in docs),
        "passed_in_budget": sum(round_table.passed_in_budget(doc) == "yes" for doc in docs),
        "median_minutes_at_pass": round(statistics.median(minutes), 1) if minutes else None,
        "minutes_known": len(minutes),
        "mean_sus": round(statistics.mean(sus), 1) if sus else None,
        "hints_taken": sum(len(doc.get("hints") or []) for doc in docs),
        "sessions_with_hints": sum(bool(doc.get("hints")) for doc in docs),
        "blocks_rejected": int(sum(rejected)) if rejected else None,
        "first_run_passes": len(first),
        "first_run_passes_no_hint": sum(not doc.get("hints") for doc in first),
    }


def persona_rounds(results: Path) -> list[dict[str, Any]]:
    """Rounds in the order they were run: one per image tag."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for path, doc in round_table.load_summaries(results):
        doc.setdefault("session_id", path.parent.name)
        tag = str(doc.get("image") or "").rpartition(":")[2] or doc["session_id"].split("--")[0]
        groups.setdefault(tag, []).append(doc)
    return sorted((round_facts(tag, docs) for tag, docs in groups.items()), key=lambda r: (r["last_started"], r["tag"]))


def image_tags(tree: Path, image: str, results: Path, rounds: list[dict[str, Any]]) -> dict[str, list[str]]:
    pattern = re.compile(rf"(?<![\w-]){re.escape(image)}:([a-z][\w.-]*\d[\w.-]*)")
    text = "\n".join(read(p) for p in files_under(tree, "docs", "trusted", "tests")
                     if p.suffix in (".md", "") and p.stat().st_size < pace.MAX_TEXT_BYTES)
    recovered = read(results.parent / "recovered/p-runs.tsv")
    return {"persona_rounds": [r["tag"] for r in rounds],
            "tree_docs": sorted({t.rstrip(".") for t in pattern.findall(text)}),
            "recovered_runs": sorted({t.rstrip(".") for t in pattern.findall(recovered)})}


# ---------------------------------------------------------------- the registry

def load_sources(path: Path) -> dict[str, Any]:
    return yaml.safe_load(read(path))


def scenario_facts(name: str, source: dict[str, Any], worktrees: Path, personas: Path) -> dict[str, Any]:
    results = personas / source["personas"]
    rounds = persona_rounds(results) if results.is_dir() else []
    entry: dict[str, Any] = {"name": name, "title": source.get("title", name), "worktree": source["worktree"],
                             "image": source["image"], "persona_images": source.get("persona_images") or [],
                             "rounds": rounds, "error": None}
    with tempfile.TemporaryDirectory(prefix="registry-") as tmp:
        tree, scratch = Path(tmp) / "tree", Path(tmp) / "scratch"
        tree.mkdir()
        try:
            entry.update(export_head(worktrees / source["worktree"], tree))
        except (subprocess.CalledProcessError, OSError) as exc:
            detail = getattr(exc, "stderr", None)
            entry["error"] = f"worktree not readable: {detail.decode().strip() if detail else exc}"
            return entry
        manifest = manifest_facts(tree)
        entry["manifest"] = manifest
        entry["size"] = size_facts(tree, manifest["levels"], scratch)
        entry["hints"] = hint_count(tree)
        entry["mutants"] = mutant_facts(tree, manifest["checks"], manifest["levels"])
        entry["evidence"] = evidence_facts(tree, manifest["checks"])
        entry["void"] = void_facts(tree)
        entry["run"] = run_facts(tree)
        entry["margins"] = margin_facts(tree)
        entry["image_tags"] = image_tags(tree, source["image"], results, rounds)
    return entry


def build(sources: dict[str, Any], personas: Path, only: list[str] | None = None) -> dict[str, Any]:
    worktrees = Path(sources["worktrees"]).expanduser()
    return {"schema": SCHEMA, "scenarios": [scenario_facts(name, source, worktrees, personas)
                                            for name, source in sources["scenarios"].items()
                                            if only is None or name in only]}


def dash(value: Any) -> str:
    return "n/a" if value is None else round_table.number(value)


def baseline_label(manifest: dict[str, Any]) -> str:
    baseline = manifest["baseline"]
    if baseline is None:
        return "none"
    if isinstance(baseline, dict):
        return ", ".join(f"L{level}: {len(ids)}" for level, ids in baseline.items())
    return str(len(baseline))


def mutants_label(mutants: dict[str, Any]) -> str:
    if not mutants["expected_files"]:
        return f"{mutants['patches']} patches, no EXPECTED"
    parts = [("" if level == "all" else f"L{level}: ") + ", ".join(f"{n} {v}" for v, n in sorted(c.items()))
             for level, c in sorted(mutants["counts"].items())]
    if mutants["unparsed"]:
        parts.append(f"{len(mutants['unparsed'])} lines unparsed")
    return f"{mutants['mutants']} ({'; '.join(parts)})"


def markdown(registry: dict[str, Any]) -> str:
    lines = [
        "# Scenario registry", "",
        "Generated by `factory/bin/registry` from the scenarios' HEAD commits and the persona summaries;",
        "do not edit. The map of names, worktrees and current persona images is `registry-sources.yaml`,",
        "the full record is `registry.json`, the verdicts are in `GATE.md`.", "",
        "## Scenarios", "",
        "| Scenario | Branch | HEAD | Checks | Baseline | Typed lines, starter to reference | Hints | Mutants (from EXPECTED) |",
        "|---|---|---|---|---|---|---|---|"]
    ok = [entry for entry in registry["scenarios"] if not entry["error"]]
    for entry in registry["scenarios"]:
        if entry["error"]:
            lines.append(f"| {entry['title']} | {entry['error']} |" + " |" * 6)
            continue
        manifest = entry["manifest"]
        checks = "no `scenario.yaml`" if not manifest["present"] else str(len(manifest["checks"] or []))
        sizes = ", ".join((f"L{s['level']}: " if s["level"] else "") + dash(s["typed"]) for s in entry["size"])
        lines.append(f"| {entry['title']} | `{entry['branch']}` | `{entry['commit'][:7]}` | {checks} | "
                     f"{baseline_label(manifest)} | {sizes} | {dash(entry['hints'])} | {mutants_label(entry['mutants'])} |")
    lines += ["", "Typed lines follow `factory/personas/pace.py`: non-blank lines new or rewritten, moved code free,",
              "files under `tests/` left out. Mutants: `killed` = EXPECTED names a run check that fails on every",
              "setting, `sometimes` = on some settings only, `host_only` = only the host suite or the build fails,",
              "`survives` = nothing fails. EXPECTED is a prediction in most trees, not a measurement.", "",
              "## Task size per file", "", "| Scenario | Level | Starter | Typed lines | Files |", "|---|---|---|---|---|"]
    for entry in ok:
        for size in entry["size"]:
            files = ", ".join(f"`{name}` {n}" for name, n in sorted(size["files"].items(), key=lambda f: (-f[1], f[0])))
            note = f" ({size['note']})" if size["note"] else ""
            tests = f"; not counted: {size['test_lines']} under `tests/`" if size["test_lines"] else ""
            lines.append(f"| {entry['title']} | {size['level'] or '-'} | {size['starter'] or 'none'} | {dash(size['typed'])} | "
                         f"{files}{tests}{note} |")
    lines += ["", "## Checks and baseline", "",
              "Bold: the untouched starter passes it (`baseline` in `scenario.yaml`; at every level where the",
              "baseline is given per level).", ""]
    for entry in ok:
        manifest = entry["manifest"]
        baseline = manifest["baseline"]
        common = set(baseline or []) if not isinstance(baseline, dict) else set.intersection(*map(set, baseline.values()))
        ids = ", ".join(f"**{c}**" if c in common else c for c in manifest["checks"] or []) or "not declared"
        lines.append(f"- {entry['title']}: {ids}")
    lines += ["", "## Persona rounds", "",
              "One row per image tag, oldest first. `First run` counts sessions whose first judged run passed",
              "(infrastructure failures are not judged runs). `n/a`: the summaries of that time do not record it.", "",
              "| Scenario | Image tag | Sessions | Passed | In budget | Median minutes at pass | Mean SUS | Hints taken | Rejected blocks | First run |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for entry in registry["scenarios"]:
        for r in entry["rounds"]:
            minutes = dash(r["median_minutes_at_pass"])
            if r["median_minutes_at_pass"] is not None and r["minutes_known"] < r["passed"]:
                minutes += f" ({r['minutes_known']} of {r['passed']} known)"
            current = " (current)" if r["tag"] in entry["persona_images"] else ""
            lines.append(f"| {entry['title']} | `{r['tag']}`{current} | {r['sessions']} | {r['passed']} | {r['passed_in_budget']} | "
                         f"{minutes} | {dash(r['mean_sus'])} | {r['hints_taken']} | {dash(r['blocks_rejected'])} | {r['first_run_passes']} |")
        if not entry["rounds"]:
            lines.append(f"| {entry['title']} | no round |" + " |" * 8)
    lines += ["", "## Image tags seen", "",
              "| Scenario | Persona image now | In persona rounds | In the tree's documents | In the recovered runs |",
              "|---|---|---|---|---|"]
    for entry in ok:
        cells = [entry["persona_images"], *entry["image_tags"].values()]
        lines.append(f"| {entry['title']} | " + " | ".join(", ".join(f"`{t}`" for t in c) or "none" for c in cells) + " |")
    return "\n".join(lines) + "\n"
