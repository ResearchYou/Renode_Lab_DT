#!/usr/bin/env python3
"""The mutation matrix: firmware trees, predictions and the comparison with a run.

    mutants.py make NAME DEST          one mutant's firmware tree
    mutants.py prepare DEST [--level L]  the pack of one level for `lab batch`: its trees, and DEST/ROWS.tsv
    mutants.py predict [NAME..]        EXPECTED lines from the host suite and native flights, in their sections
                                       (NAME is a mutant, redteam_NAME or accepted_NAME; default every row)
    mutants.py rate NAME COUNT FIRST  how many of COUNT native evaluations a red-team tree, a mutant or an
                                      accepted solution passes

`python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level L RUNS` compares the results.
A patch starts with "Level: N" and "Base: reference|starter" (that level's starter). A mutant belongs
to the level whose participant writes the module it changes (the file is not given at that level).
EXPECTED has one `[level N]` section per level; accepted solutions are shared by every level.
Mutants run at seeds 1 and 2; red-team trees at the fixed seeds 301 and 302.
"""

from __future__ import annotations

import concurrent.futures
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
NOT_FLOWN = {"build", "native-tests"}


def names() -> list[str]:
    return sorted(path.stem for path in PATCHES.glob("*.patch"))


def header(name: str, folder: Path = PATCHES) -> dict[str, str]:
    head = (folder / f"{name}.patch").read_text().split("--- a/", 1)[0]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def given_modules(level: int | str) -> list[str]:
    """The files a level gives complete, from the Dockerfile's case statement."""
    text = (ROOT / "docker" / "Dockerfile").read_text()
    branch = re.search(rf"^ +{level}\)(.*?);;", text, re.M | re.S)
    if not branch:
        raise ValueError(f"the Dockerfile has no level {level}")
    return re.findall(r"cp /tmp/reference/(\w+\.c) /workspace/firmware/src/\1", branch[1])


def starter(level: int | str, dest: Path) -> Path:
    shutil.copytree(ROOT / "firmware", dest)
    for name in given_modules(level):
        shutil.copyfile(ROOT / "reference" / "firmware" / "src" / name, dest / "src" / name)
    return dest


def make(name: str, dest: Path, folder: Path = PATCHES) -> Path:
    dest, info = Path(dest), header(name, folder)
    if info["Base"] == "starter":
        starter(info["Level"], dest)
    else:
        shutil.copytree(ROOT / "reference" / "firmware", dest)
    subprocess.run(["patch", "-p1", "--quiet", "--no-backup-if-mismatch", "-i", str(folder / f"{name}.patch")],
                   cwd=dest, check=True)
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
        return list(LEVELS)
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
            shutil.copyfile(ROOT / "reference" / "firmware" / "src" / module, tree / "src" / module)
    return tree


def expected(level: int | str | None = None) -> dict[str, matrix.Expectation]:
    """The rows of one level, or of every level when level is None.

    An accepted solution is in the shared part of EXPECTED and so in every level."""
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


def line(name: str, failed: list[set[str]], kind: str = "") -> str:
    always, some = set.intersection(*failed), set.union(*failed)
    show = lambda ids: ",".join(sorted(ids)) or "-"  # noqa: E731
    return f"{name}: always={show(always)} sometimes={show(some - always)}" + (f" class={kind}" if kind else "")


def prepare(dest: Path, level: int | str = "1") -> None:
    """The pack of one level for `lab batch`: the reference and its repeat row, the mutants and
    red-team trees the rule gives this level, and every accepted solution, with their trees.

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
    # The control twice in one batch: its evidence (scenario.yaml, evidence_files) must be equal byte for byte.
    row("reference@s1", "reference", "QUAD_SEED=1")
    row("reference@s1-again", "reference", "QUAD_SEED=1")
    for name in names():
        if level not in patch_levels(name):
            continue
        make(name, dest / name)
        for seed in PACK_SEEDS:
            row(f"{name}@s{seed}", name, f"QUAD_SEED={seed} QUAD_FLY_ANYWAY=1")
    for name in accepted():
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


def fly_natively(tree: Path, work: Path, seeds=SEEDS, cflags=("-D__arm__",)) -> list[set[str]]:
    """The checks that fail in each evaluation, from native flights, which know nothing of timing."""
    import seed_pair
    import validate

    exe = work / "fly"
    subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), *cflags], check=True)
    out = []
    for seed in seeds:
        failed = set()
        for one in (seed, seed_pair.second_seed(seed)):
            flight = work / f"flight-{one}"
            if not flight.is_dir():
                flight.mkdir()
                subprocess.run([str(exe), str(one), str(flight)], check=True, timeout=300)
            failed |= {cid for cid, outcome in validate.judge_flight(flight).items() if not outcome.passed}
        out.append(failed)
    return out


def _passes(job: tuple[str, int]) -> bool:
    """One evaluation; the claims are looked at first, because they fail most guesses."""
    import flight_metrics as fm
    import seed_pair
    import validate

    exe, seed = job
    with tempfile.TemporaryDirectory() as tmp:
        flights = []
        for one in (seed, seed_pair.second_seed(seed)):
            flights.append(Path(tmp, str(one)))
            flights[-1].mkdir()
            subprocess.run([exe, str(one), str(flights[-1])], check=True, timeout=300)
            events = fm.parse_events(flights[-1] / "events.log")
            fault, claims = fm.fault_event(events)[1], fm.mode_events(events, 3)
            if not claims or not fault <= claims[0] / 1e6 <= fault + validate.MISSING_DELAY_S:
                return False  # baro-fault fails: its own limits are not wider for either fault
        for flight in flights:
            validate._read_flight.cache_clear()
            if not all(outcome.passed for outcome in validate.judge_flight(flight).values()):
                return False
        return True


def rate(tree: Path, count: int, first: int) -> tuple[int, int]:
    """(passed, failed) native evaluations of a tree, seeds FIRST to FIRST + COUNT - 1."""
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ProcessPoolExecutor(4) as pool:
        exe = Path(tmp) / "fly"
        subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), "-D__arm__"], check=True)
        passed = sum(pool.map(_passes, [(str(exe), seed) for seed in range(first, first + count)], chunksize=5))
    return passed, count - passed


def host_suite(tree: Path, work: Path, seed: int = 1, cflags=()) -> list[dict]:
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
    cases, checks = suite.build(seed)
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
                red = {"native-tests"} if any(not row["ok"] for row in host_suite(tree, Path(tmp))) else set()
                out.append((level, name, line(name, [failed | red for failed in fly_natively(tree, Path(tmp))])))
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
    elif command == "rate" and len(rest) == 3:
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            if rest[0] in red_teams():
                red_team(rest[0], tree)
            else:
                make(rest[0], tree, ACCEPTED if rest[0] in accepted() else PATCHES)
            passed, failed = rate(tree, int(rest[1]), int(rest[2]))
        p, n, z = passed / (passed + failed), passed + failed, 1.96
        mid, half = (p + z * z / 2 / n) / (1 + z * z / n), z * ((p * (1 - p) + z * z / 4 / n) / n) ** 0.5 / (1 + z * z / n)
        print(f"{rest[0]}: {passed} of {n} pass, {100 * p:.1f} % (95 %: {100 * (mid - half):.1f} to {100 * (mid + half):.1f})")
    elif command == "predict":
        predict(rest)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
