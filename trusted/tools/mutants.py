#!/usr/bin/env python3
"""The mutation matrix: firmware trees, predictions and the comparison with a run.

    mutants.py make NAME DEST         one mutant's firmware tree
    mutants.py prepare DEST [SEED..]  every tree, and DEST/jobs.txt for batch_runner.py
    mutants.py predict [NAME..]       EXPECTED lines from the host suite and native flights
    mutants.py compare RESULTS        batch_runner's output against EXPECTED; exit code 1 on a difference

A patch starts with "Level: N" and "Base: reference|starter" (that level's starter). The level is
the one whose participant could write it; the run itself is the same at every level. Seeds default
to 301 and 302.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PATCHES = ROOT / "trusted" / "mutations"
SEEDS = (301, 302)
NOT_FLOWN = {"build", "native-tests"}


def names() -> list[str]:
    return sorted(path.stem for path in PATCHES.glob("*.patch"))


def header(name: str) -> dict[str, str]:
    head = (PATCHES / f"{name}.patch").read_text().split("--- a/", 1)[0]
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


def make(name: str, dest: Path) -> Path:
    dest, info = Path(dest), header(name)
    if info["Base"] == "starter":
        starter(info["Level"], dest)
    else:
        shutil.copytree(ROOT / "reference" / "firmware", dest)
    subprocess.run(["patch", "-p1", "--quiet", "--no-backup-if-mismatch", "-i", str(PATCHES / f"{name}.patch")],
                   cwd=dest, check=True)
    return dest


def red_team(name: str, dest: Path) -> Path:
    """The reference with the modules of redteam/NAME in place of its own."""
    shutil.copytree(ROOT / "reference" / "firmware", dest)
    for module in (ROOT / "redteam" / name).glob("*.c"):
        shutil.copyfile(module, dest / "src" / module.name)
    return dest


def expected() -> dict[str, dict[str, object]]:
    out = {}
    for line in (PATCHES / "EXPECTED").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, fields = line.split(":", 1)
            row = dict(field.split("=", 1) for field in fields.split())
            for key in ("always", "sometimes"):
                row[key] = set() if row[key] == "-" else set(row[key].split(","))
            out[name] = row
    return out


def line(name: str, failed: list[set[str]], kind: str = "") -> str:
    always, some = set.intersection(*failed), set.union(*failed)
    show = lambda ids: ",".join(sorted(ids)) or "-"  # noqa: E731
    return f"{name}: always={show(always)} sometimes={show(some - always)}" + (f" class={kind}" if kind else "")


def prepare(dest: Path, seeds=SEEDS) -> None:
    """The reference, the starters, the mutants and the red team, with one jobs file for all."""
    dest.mkdir(parents=True)
    trees = {"reference": lambda to: shutil.copytree(ROOT / "reference" / "firmware", to)}
    trees |= {f"starter_l{level}": lambda to, level=level: starter(level, to) for level in (1, 2, 3)}
    trees |= {name: lambda to, name=name: make(name, to) for name in names()}
    trees |= {f"redteam_{path.name}": lambda to, name=path.name: red_team(name, to)
              for path in sorted((ROOT / "redteam").iterdir()) if path.is_dir()}
    jobs = []
    for name, lay_out in trees.items():
        lay_out(dest / name)
        jobs += [f"E {name}-s{seed} {name} {seed}" for seed in seeds]
    (dest / "jobs.txt").write_text("\n".join(jobs) + "\n")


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


def compare(results: Path) -> int:
    different = 0
    for name, want in expected().items():
        found = {}
        for path in sorted(results.glob(f"{name}-s*/results.json")):
            if re.fullmatch(re.escape(name) + r"-s\d+", path.parent.name):
                doc = json.loads(path.read_text())
                found[path.parent.name] = None if doc["void"] else {c["id"] for c in doc["checks"] if c["passed"] is False}
        if len(found) < 2 or None in found.values():
            print(f"MISSING {name}: {len(found)} evaluations, {sum(v is None for v in found.values())} of them void")
            different += 1
            continue
        failed = list(found.values())
        always = set.intersection(*failed)
        some = set.union(*failed) - always
        same = always == want["always"] and some == want["sometimes"]
        kind = want.get("class") or ("killed" if always - NOT_FLOWN else "SURVIVES")
        print(f"{'MATCH' if same else 'DIFF '} {line(name, failed)} ({kind})")
        if not same:
            print(f"      expected {line(name, [want['always'], want['always'] | want['sometimes']])}")
        different += not same or kind == "SURVIVES"
    print(f"{len(expected()) - different} of {len(expected())} as expected")
    return 1 if different else 0


def main(argv: list[str]) -> int:
    command, rest = (argv or [""])[0], argv[1:]
    if command == "make" and len(rest) == 2:
        make(rest[0], Path(rest[1]))
    elif command == "prepare" and rest:
        prepare(Path(rest[0]), tuple(map(int, rest[1:])) or SEEDS)
    elif command == "predict":
        predict(rest)
    elif command == "compare" and len(rest) == 1:
        return compare(Path(rest[0]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
