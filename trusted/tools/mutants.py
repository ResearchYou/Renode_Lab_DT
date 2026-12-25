#!/usr/bin/env python3
"""The mutation matrix: firmware trees, predictions and the comparison with a run.

    mutants.py make NAME DEST         one mutant's firmware tree
    mutants.py prepare DEST [SEED..]  the pack for `lab batch`: every tree, and DEST/ROWS.tsv
    mutants.py predict [NAME..]       EXPECTED lines from the host suite and native flights
    mutants.py rate NAME COUNT FIRST  how many of COUNT native evaluations a red-team tree, a mutant or an
                                      accepted solution passes

`python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED RUNS` compares the results.
A patch starts with "Level: N" and "Base: reference|starter" (that level's starter). The level is
the one whose participant could write it; the run itself is the same at every level. Seeds default
to 301 and 302.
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
SEEDS = (301, 302)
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


def expected() -> dict[str, matrix.Expectation]:
    """Mutants, red-team trees (as redteam_NAME) and accepted solutions (as accepted_NAME) with their predictions."""
    return matrix.parse_expected((PATCHES / "EXPECTED").read_text()).mutants


def red_teams() -> list[str]:
    return sorted(path.name for path in (ROOT / "redteam").iterdir() if path.is_dir())


def accepted() -> list[str]:
    """Right solutions that are not ours in style: the grader must pass them at every seed."""
    return sorted(path.stem for path in ACCEPTED.glob("*.patch"))


def line(name: str, failed: list[set[str]], kind: str = "") -> str:
    always, some = set.intersection(*failed), set.union(*failed)
    show = lambda ids: ",".join(sorted(ids)) or "-"  # noqa: E731
    return f"{name}: always={show(always)} sometimes={show(some - always)}" + (f" class={kind}" if kind else "")


def prepare(dest: Path, seeds=SEEDS) -> None:
    """The reference, the starter of level 1, the mutants, the red team and the accepted solutions,
    each at every seed, and the reference once again. The modules come from the tree and the rest is the same in all three images, so one matrix serves the three levels."""
    dest.mkdir(parents=True)
    trees = {"reference": lambda to: shutil.copytree(ROOT / "reference" / "firmware", to)}
    trees |= {"starter": lambda to: starter(1, to)}
    trees |= {name: lambda to, name=name: make(name, to) for name in names()}
    trees |= {f"redteam_{name}": lambda to, name=name: red_team(name, to) for name in red_teams()}
    trees |= {f"accepted_{name}": lambda to, name=name: make(name, to, ACCEPTED) for name in accepted()}
    rows = []
    for name, lay_out in trees.items():
        lay_out(dest / name)
        rows += [f"{name}@s{seed}\t{name}\tQUAD_SEED={seed} QUAD_FLY_ANYWAY=1" for seed in seeds]
    # The control twice in one batch: its evidence (scenario.yaml, evidence_files) must be equal byte for byte.
    rows.insert(len(seeds), rows[0].replace("\t", "-again\t", 1))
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


def predict(which: list[str]) -> None:
    for name in which or names():
        with tempfile.TemporaryDirectory() as tmp:
            tree = make(name, Path(tmp) / "tree")
            red = {"native-tests"} if any(not row["ok"] for row in host_suite(tree, Path(tmp))) else set()
            print(line(name, [failed | red for failed in fly_natively(tree, Path(tmp))]), flush=True)


def main(argv: list[str]) -> int:
    command, rest = (argv or [""])[0], argv[1:]
    if command == "make" and len(rest) == 2:
        make(rest[0], Path(rest[1]))
    elif command == "prepare" and rest:
        prepare(Path(rest[0]), tuple(map(int, rest[1:])) or SEEDS)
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
