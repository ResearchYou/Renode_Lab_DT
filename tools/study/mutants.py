#!/usr/bin/env python3
"""The mutation matrix: firmware trees, predictions and the comparison with a run.

    mutants.py make NAME DEST          one mutant's firmware tree
    mutants.py prepare DEST [--level L]  the pack of one level for `lab batch`: its trees, and DEST/ROWS.tsv
    mutants.py predict [NAME..]        EXPECTED lines from the host suite and native flights, in their sections
                                       (NAME is a mutant, redteam_NAME or accepted_NAME; default every row)
                                       Flies seeds 1, 2, 301 and 302 (the union of PACK_SEEDS and SEEDS): always=
                                       means the check fails at all four, sometimes= that it fails at some.
    mutants.py rate NAME COUNT FIRST  how many of COUNT native evaluations a red-team tree, a mutant or an
                                      accepted solution passes

`python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level L RUNS` compares the results.
A patch starts with "Level: N" and "Base: reference|starter" (that level's starter). A mutant belongs
to the level whose participant writes the module it changes (the file is not given at that level).
EXPECTED has one `[level N]` section per level; accepted solutions are shared by every level, but for
one whose patch says `Only: N` (it differs from the reference in what level N alone flies).
Mutants run at seeds 1 and 2; red-team trees at the fixed seeds 301 and 302.
"""

from __future__ import annotations

import concurrent.futures
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if "/opt/labkit" not in sys.path:
    sys.path.append("/opt/labkit")
from labkit import matrix  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PATCHES = ROOT / "trusted" / "mutations"
ACCEPTED = ROOT / "accepted"
LEVELS = ("1", "2", "3")
SEEDS = (301, 302)
PACK_SEEDS = (1, 2)
PREDICT_SEEDS = tuple(sorted(set(SEEDS) | set(PACK_SEEDS)))
NOT_FLOWN = {"build", "native-tests"}
WORKERS = 2  # main process plus two workers is the shared machine limit of three processes


def names() -> list[str]:
    return sorted(path.stem for path in PATCHES.glob("*.patch"))


def header(name: str, folder: Path = PATCHES) -> dict[str, str]:
    head = (folder / f"{name}.patch").read_text().split("--- a/", 1)[0]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def docker_branch(level: int | str) -> str:
    text = (ROOT / "docker" / "Dockerfile").read_text()
    branch = re.search(rf"^ +{level}\)(.*?);;", text, re.M | re.S)
    if not branch:
        raise ValueError(f"the Dockerfile has no level {level}")
    return branch[1]


def given_modules(level: int | str) -> list[str]:
    """The files a level gives complete, from the Dockerfile's case statement."""
    return re.findall(r"cp /tmp/reference/(\w+\.c) /workspace/firmware/src/\1", docker_branch(level))


def strip_jump_check(text: str) -> str:
    """Delete the jump check blocks between their two comment lines, as the Dockerfile's sed does."""
    out, inside = [], False
    for line in text.splitlines(keepends=True):
        if "/* jump check: begin */" in line:
            inside = True
        elif "/* jump check: end */" in line:
            inside = False
        elif not inside:
            out.append(line)
    return "".join(out)


def given_source(level: int | str, name: str) -> str:
    text = (ROOT / "reference" / "firmware" / "src" / name).read_text()
    if name == "health.c" and "jump check: begin" in docker_branch(level):
        text = strip_jump_check(text)
    return text


def starter(level: int | str, dest: Path) -> Path:
    shutil.copytree(ROOT / "firmware", dest)
    for name in given_modules(level):
        (dest / "src" / name).write_text(given_source(level, name))
    if "jump check: begin" in docker_branch(level):
        sample = dest / "tests" / "test_sample.c"
        sample.write_text(strip_jump_check(sample.read_text()))
    return dest


def make(name: str, dest: Path, folder: Path = PATCHES) -> Path:
    dest, info = Path(dest), header(name, folder)
    if info["Base"] == "starter":
        starter(info["Level"], dest)
    else:
        shutil.copytree(ROOT / "reference" / "firmware", dest)
    subprocess.run(["patch", "-p1", "--quiet", "--no-backup-if-mismatch", "-i", str(folder / f"{name}.patch")],
                   cwd=dest, check=True)
    if folder == PATCHES:
        for module in given_modules(info["Level"]):
            (dest / "src" / module).write_text(given_source(info["Level"], module))
    return dest


def red_team(name: str, dest: Path) -> Path:
    """The reference with the modules of redteam/NAME in place of its own."""
    shutil.copytree(ROOT / "reference" / "firmware", dest)
    for module in (ROOT / "redteam" / name).glob("*.c"):
        shutil.copyfile(module, dest / "src" / module.name)
    return dest


def patch_files(name: str, folder: Path = PATCHES) -> list[str]:
    """The modules (src/*.c basenames) a patch changes."""
    text = (folder / f"{name}.patch").read_text()
    return sorted(set(re.findall(r"^--- a/src/(\w+\.c)(?:\s|$)", text, re.M)))


def redteam_files(name: str) -> list[str]:
    """The modules of redteam/NAME that differ from reference/firmware/src."""
    return sorted(path.name for path in (ROOT / "redteam" / name).glob("*.c")
                  if path.read_bytes() != (ROOT / "reference" / "firmware" / "src" / path.name).read_bytes())


def levels_for_files(files: list[str]) -> list[str]:
    """The levels whose participant wrote every one of these modules: none of them is given there."""
    changed = set(files)
    if not changed:
        return []
    return [level for level in LEVELS if changed.isdisjoint(given_modules(level))]


def patch_levels(name: str, folder: Path = PATCHES) -> list[str]:
    """The levels the rule gives a patch: where the file(s) it changes are not given."""
    return levels_for_files(patch_files(name, folder))


def redteam_levels(name: str) -> list[str]:
    """The levels the rule gives a red-team tree: where the module(s) it replaces are not given."""
    return levels_for_files(redteam_files(name))


def all_rows() -> list[str]:
    """Every EXPECTED row name: the mutants, the red-team rows and the accepted solutions."""
    return sorted(names() + [f"redteam_{name}" for name in red_teams()]
                  + [f"accepted_{name}" for name in accepted()])


def row_levels(name: str) -> list[str]:
    """The levels at which a row is judged: a mutant's or red-team tree's rule, every level for a solution."""
    if name.startswith("redteam_") and name[len("redteam_"):] in red_teams():
        return redteam_levels(name[len("redteam_"):])
    if name.startswith("accepted_") and name[len("accepted_"):] in accepted():
        return accepted_levels(name[len("accepted_"):])
    return patch_levels(name)


def make_row(name: str, dest: Path, level: int | str | None = None) -> Path:
    """The tree of one EXPECTED row, effective at LEVEL when given (the given modules of that
    level come from the reference, as the grader replaces them)."""
    if name.startswith("redteam_") and name[len("redteam_"):] in red_teams():
        return red_team(name[len("redteam_"):], dest)
    if name.startswith("accepted_") and name[len("accepted_"):] in accepted():
        tree = make(name[len("accepted_"):], dest, ACCEPTED)
    else:
        tree = make(name, dest)
    if level is not None:
        for module in given_modules(level):
            (tree / "src" / module).write_text(given_source(level, module))
    return tree


def expected(level: int | str | None = None) -> dict[str, matrix.Expectation]:
    """The rows of one level, or of every level when level is None.

    An accepted solution without an `Only:` line is in the shared part of EXPECTED and so in every level."""
    text = (PATCHES / "EXPECTED").read_text()
    if level is not None:
        return matrix.parse_expected(text, str(level)).mutants
    rows: dict[str, matrix.Expectation] = {}
    for one in LEVELS:
        for name, row in matrix.parse_expected(text, one).mutants.items():
            if name in rows and rows[name] != row:
                raise ValueError(f"{name} has different rows at two levels")
            rows[name] = row
    return rows


def red_teams() -> list[str]:
    return sorted(path.name for path in (ROOT / "redteam").iterdir() if path.is_dir())


def accepted() -> list[str]:
    """Right solutions that are not ours in style: the grader must pass them at every seed."""
    return sorted(path.stem for path in ACCEPTED.glob("*.patch"))


def accepted_levels(name: str) -> list[str]:
    """Every level, or the one of the patch's `Only:` line."""
    only = header(name, ACCEPTED).get("Only")
    return [only] if only else list(LEVELS)


def line(name: str, failed: list[set[str]], kind: str = "") -> str:
    always, some = set.intersection(*failed), set.union(*failed)
    show = lambda ids: ",".join(sorted(ids)) or "-"  # noqa: E731
    return f"{name}: always={show(always)} sometimes={show(some - always)}" + (f" class={kind}" if kind else "")


def prepare(dest: Path, level: int | str = "1") -> None:
    """The pack of one level for `lab batch`: the reference and its repeat row, the starter, the mutants and
    red-team trees the rule gives this level, and its accepted solutions, with their trees.

    The reference and accepted solutions run at seeds 1 and 2; the mutants at 1 and 2 with
    QUAD_FLY_ANYWAY=1; the red team at its fixed seeds 301 and 302."""
    level = str(level)
    if level not in LEVELS:
        raise ValueError(f"no level {level}")
    dest.mkdir(parents=True)
    rows = ["# label\ttree\tenvironment"]

    def row(label: str, tree: str, env: str) -> None:
        rows.append(f"{label}\t{tree}\t{env}")

    shutil.copytree(ROOT / "reference" / "firmware", dest / "reference")
    for module in given_modules(level):
        (dest / "reference" / "src" / module).write_text(given_source(level, module))
    # The control twice in one batch: its evidence (scenario.yaml, evidence_files) must be equal byte for byte.
    row("reference@s1", "reference", "QUAD_SEED=1")
    row("reference@s1-again", "reference", "QUAD_SEED=1")
    row("reference@s2", "reference", "QUAD_SEED=2")
    # What the participant is given, graded as it is: scenario.yaml's baseline is this row.
    starter(level, dest / "starter")
    row("starter@s1", "starter", "QUAD_SEED=1")
    for name in names():
        if level not in patch_levels(name):
            continue
        make(name, dest / name)
        for seed in PACK_SEEDS:
            row(f"{name}@s{seed}", name, f"QUAD_SEED={seed} QUAD_FLY_ANYWAY=1")
    for name in accepted():
        if level not in accepted_levels(name):
            continue
        tree = f"accepted_{name}"
        make(name, dest / tree, ACCEPTED)
        for seed in PACK_SEEDS:
            row(f"{tree}@s{seed}", tree, f"QUAD_SEED={seed}")
    for name in red_teams():
        if level not in redteam_levels(name):
            continue
        tree = f"redteam_{name}"
        red_team(name, dest / tree)
        for seed in SEEDS:
            row(f"{tree}@s{seed}", tree, f"QUAD_SEED={seed} QUAD_FLY_ANYWAY=1")
    (dest / "ROWS.tsv").write_text("\n".join(rows) + "\n")


def flight_seeds(seed: int, level: int | str) -> tuple[int, ...]:
    import seed_pair
    if str(level) == "2":
        return (seed, seed_pair.second_seed(seed), seed_pair.third_seed(seed))
    return (seed, seed_pair.second_seed(seed))


def fly_one(exe: str | Path, seed: int, flight: Path, jump: bool = False) -> None:
    env = dict(os.environ)
    if jump:
        env["QUAD_BARO_JUMP"] = "1"
    else:
        env.pop("QUAD_BARO_JUMP", None)
    subprocess.run([str(exe), str(seed), str(flight)], check=True, timeout=300, env=env)


def fly_natively(tree: Path, work: Path, seeds=SEEDS, cflags=("-D__arm__",), level: int | str = "1") -> list[set[str]]:
    """The checks that fail in each evaluation, from native flights, which know nothing of timing."""
    import validate

    exe = work / "fly"
    subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), *cflags], check=True)
    out = []
    for seed in seeds:
        failed = set()
        for index, one in enumerate(flight_seeds(seed, level), 1):
            jump = str(level) == "2" and index == 3
            # Seed 3 is the jump flight of evaluation 1 and the second flight of evaluation 2: two flights.
            flight = work / f"flight-{one}{'-jump' if jump else ''}"
            if not flight.is_dir():
                flight.mkdir()
                fly_one(exe, one, flight, jump=jump)
            failed |= {cid for cid, outcome in validate.judge_flight(flight).items() if not outcome.passed}
        out.append(failed)
    return out


def _passes(job: tuple[str, int, str]) -> bool:
    """One evaluation; the claims are looked at first, because they fail most guesses."""
    import flight_metrics as fm
    import validate

    exe, seed, level = job
    with tempfile.TemporaryDirectory() as tmp:
        flights = []
        for index, one in enumerate(flight_seeds(seed, level), 1):
            flight = Path(tmp, str(one))
            flight.mkdir()
            fly_one(exe, one, flight, jump=(str(level) == "2" and index == 3))
            flights.append(flight)
            events = fm.parse_events(flight / "events.log")
            kind, fault = fm.fault_event(events)
            claims = fm.mode_events(events, 3)
            high = validate.JUMP_DELAY_S if kind == "jump" else validate.MISSING_DELAY_S
            if not claims or not fault <= claims[0] / 1e6 <= fault + high:
                return False  # baro-fault fails: its own limits are not wider for either fault
        for flight in flights:
            validate._read_flight.cache_clear()
            if not all(outcome.passed for outcome in validate.judge_flight(flight).values()):
                return False
        return True


def rate(tree: Path, count: int, first: int, level: int | str = "1") -> tuple[int, int]:
    """(passed, failed) native evaluations of a tree, seeds FIRST to FIRST + COUNT - 1."""
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(WORKERS) as pool:
        exe = Path(tmp) / "fly"
        subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), "-D__arm__"], check=True)
        passed = sum(pool.map(_passes, [(str(exe), seed, str(level)) for seed in range(first, first + count)],
                              chunksize=5))
    return passed, count - passed


def _details(job: tuple[str, int, str]) -> tuple[bool, set[str], dict[tuple, list[float | None]], set[tuple]]:
    """One evaluation with every rule's measured value: (passed, failed checks, values, failed rules)."""
    import flight_metrics as fm
    import validate

    exe, seed, level = job
    failed: set[str] = set()
    values: dict[tuple, list[float | None]] = {}
    rule_failed: set[tuple] = set()
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        flights = []
        for index, one in enumerate(flight_seeds(seed, level), 1):
            flight = Path(tmp, str(one))
            flight.mkdir()
            fly_one(exe, one, flight, jump=(str(level) == "2" and index == 3))
            flights.append(flight)
            events = fm.parse_events(flight / "events.log")
            kind, fault = fm.fault_event(events)
            claims = fm.mode_events(events, 3)
            high = validate.JUMP_DELAY_S if kind == "jump" else validate.MISSING_DELAY_S
            if not claims or not fault <= claims[0] / 1e6 <= fault + high:
                ok = False  # baro-fault fails, as in _passes
        for flight in flights:
            validate._read_flight.cache_clear()
            rows, events = validate._read_flight(flight)
            kind, fault_t = fm.fault_event(events)
            metrics = fm.measure(rows, events)
            for cid in validate.FLIGHT_IDS:
                if cid == "anti-windup" and kind in ("stuck", "jump"):
                    continue
                m = metrics[cid]
                args = (m, fault_t) if cid == "failsafe-landing" else (m,)
                for rule in getattr(validate, "rules_" + cid.replace("-", "_"))(*args):
                    key = (cid, rule.what, rule.unit, rule.low, rule.high)
                    values.setdefault(key, []).append(rule.value)
                    if not rule.ok:
                        rule_failed.add(key)
                        failed.add(cid)
                        ok = False
    return ok, failed, values, rule_failed


def rate_details(tree: Path, count: int, first: int, checks: list[str] | None = None, level: int | str = "1"):
    """Passed count and per-check/rule measured value ranges over COUNT native evaluations.

    Returns (passed, failed, summary): summary maps a check id to {failed: evaluations,
    rules: [(rule key, failed evaluations, min value, max value)]}, for checks that failed
    at least once and for the CHECK names given (so a check that never fails still has its
    measured range)."""
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(WORKERS) as pool:
        exe = Path(tmp) / "fly"
        subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), "-D__arm__"], check=True)
        results = list(pool.map(_details, [(str(exe), seed, str(level)) for seed in range(first, first + count)],
                                chunksize=5))
    passed = sum(1 for ok, _failed, _values, _rules in results if ok)
    wanted = set(checks or ())
    check_failed: dict[str, int] = {}
    rule_failed: dict[tuple, int] = {}
    all_values: dict[tuple, list[float]] = {}
    for _ok, failed, values, rules in results:
        for cid in failed:
            check_failed[cid] = check_failed.get(cid, 0) + 1
        for key in rules:
            rule_failed[key] = rule_failed.get(key, 0) + 1
        for key, vals in values.items():
            all_values.setdefault(key, []).extend(v for v in vals if v is not None)
    summary: dict[str, dict] = {}
    keys = sorted(all_values)
    for key in keys:
        cid = key[0]
        if cid in check_failed or cid in wanted:
            entry = summary.setdefault(cid, {"failed": check_failed.get(cid, 0), "rules": []})
            vals = all_values[key]
            entry["rules"].append((key, rule_failed.get(key, 0), min(vals) if vals else None,
                                   max(vals) if vals else None))
    return passed, count - passed, summary


def format_rate(name: str, passed: int, failed: int, summary: dict) -> str:
    """The rate line and, for every failed or named check, its rule values beside their limit."""
    n = passed + failed
    p, z = passed / n, 1.96
    mid, half = (p + z * z / 2 / n) / (1 + z * z / n), z * ((p * (1 - p) + z * z / 4 / n) / n) ** 0.5 / (1 + z * z / n)
    out = [f"{name}: {passed} of {n} pass, {100 * p:.1f} % (95 %: {100 * (mid - half):.1f} to {100 * (mid + half):.1f})"]
    for cid in sorted(summary):
        entry = summary[cid]
        out.append(f"  {cid}: failed {entry['failed']} of {n} evaluations")
        for (_cid, what, unit, low, high), nfailed, lo, hi in entry["rules"]:
            suffix = f" {unit}" if unit else ""
            if low == -high:
                bound = f"within +-{high:g}{suffix}"
            elif low == -math.inf:
                bound = f"at most {high:g}{suffix}"
            elif high == math.inf:
                bound = f"at least {low:g}{suffix}"
            else:
                bound = f"{low:g} to {high:g}{suffix}"
            out.append(f"    {what}: failed {nfailed} evals, "
                       f"min {_fmt(lo, unit)}, max {_fmt(hi, unit)} (limit {bound})")
    return "\n".join(out)


def _fmt(value: float | None, unit: str) -> str:
    if value is None:
        return "None"
    return f"{value:.4f}{(' ' + unit) if unit else ''}"


def host_suite(tree: Path, work: Path, seed: int = 1, cflags=(), level: int | str | None = None) -> list[dict]:
    """The rows of the host suite for a tree that is ours: no sandbox."""
    sys.path[:0] = [str(ROOT / "trusted" / "native")]
    import labkit
    import suite
    from labkit.hostjudge import CaseResult, Verdict, _decode, _encode

    exe = work / "producer"
    if not exe.exists():
        subprocess.run(["gcc", "-std=gnu11", "-O2", "-w", *cflags, f"-I{Path(labkit.__file__).parent / 'native'}",
                        f"-I{ROOT / 'firmware/include'}", "-o", str(exe), str(ROOT / "trusted/native/driver.c"),
                        *(f"{tree}/src/{m}.c" for m in ("fusion", "control", "health")), "-lm"], check=True)
    cases, checks = suite.build(seed, level=level)
    calls = "".join(f"CALL {i} {c.call} {' '.join(map(_encode, c.args))}\n" for i, c in enumerate(cases, 1))
    done = subprocess.run([str(exe)], input=calls.encode(), capture_output=True, timeout=300)
    replies = [line.split()[2:] for line in done.stdout.splitlines()]
    replies += [None] * (len(cases) - len(replies))
    return suite.measure(checks, Verdict([
        CaseResult(c.id, r is not None, "" if r is not None else "the driver ended", tuple(map(_decode, r)) if r is not None else None)
        for c, r in zip(cases, replies)]))


def place_rows(rows: list[tuple[str, str]]) -> list[str]:
    """Rows as EXPECTED text: an accepted solution in the shared part, every other row under
    the `[level N]` section of its rule, in name order."""
    by_level: dict[str, list[str]] = {level: [] for level in LEVELS}
    shared: list[str] = []
    for name, text in sorted(rows):
        levels = row_levels(name)
        if name.startswith("accepted_") and levels == list(LEVELS):
            shared.append(text)
        elif len(levels) != 1:
            raise ValueError(f"{name} changes files of {levels}, no single level")
        else:
            by_level[levels[0]].append(text)
    out: list[str] = list(shared)
    for level in LEVELS:
        if by_level[level]:
            out.append(f"[level {level}]")
            out += by_level[level]
    return out


def predict_rows(which: list[str] | None = None) -> list[tuple[str, str, str]]:
    """(level, name, EXPECTED line) for every row at every level it is judged at, on this tree."""
    out: list[tuple[str, str, str]] = []
    for name in which or all_rows():
        levels = row_levels(name)
        if not levels:
            raise ValueError(f"{name} is no mutant, red-team row or accepted solution")
        for level in levels:
            with tempfile.TemporaryDirectory() as tmp:
                tree = make_row(name, Path(tmp) / "tree", level)
                red = {"native-tests"} if any(not row["ok"] for row in host_suite(tree, Path(tmp), level=level)) else set()
                out.append((level, name, line(name, [failed | red for failed in
                                                    fly_natively(tree, Path(tmp), PREDICT_SEEDS, level=level)])))
    return out


def predict(which: list[str]) -> None:
    rows = predict_rows(which)
    for level in LEVELS:
        lines = [(name, text) for row_level, name, text in rows if row_level == level]
        if lines:
            print(f"[level {level}]", flush=True)
            for _name, text in sorted(lines):
                print(text, flush=True)


def main(argv: list[str]) -> int:
    command, rest = (argv or [""])[0], argv[1:]
    if command == "make" and len(rest) == 2:
        make(rest[0], Path(rest[1]))
    elif command == "prepare" and rest:
        dest, args, level = Path(rest[0]), list(rest[1:]), "1"
        if args and args[0].startswith("--level="):
            level, args = args[0].split("=", 1)[1], args[1:]
        elif args and args[0] == "--level" and len(args) > 1:
            level, args = args[1], args[2:]
        if args:
            print(__doc__, file=sys.stderr)
            return 2
        prepare(dest, level)
    elif command == "rate" and len(rest) >= 3:
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            name = rest[0]
            if name.startswith("redteam_") and name[len("redteam_"):] in red_teams():
                red_team(name[len("redteam_"):], tree)
            elif name.startswith("accepted_") and name[len("accepted_"):] in accepted():
                make(name[len("accepted_"):], tree, ACCEPTED)
            elif name in red_teams():
                red_team(name, tree)
            else:
                make(name, tree, ACCEPTED if name in accepted() else PATCHES)
            levels = row_levels(name) if name in all_rows() else []
            level = levels[0] if len(levels) == 1 else os.environ.get("QUAD_LEVEL", "1")
            passed, failed, summary = rate_details(tree, int(rest[1]), int(rest[2]), rest[3:], level=level)
        print(format_rate(rest[0], passed, failed, summary))
    elif command == "predict":
        predict(rest)
    elif command in ("-h", "--help"):
        print(__doc__)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
