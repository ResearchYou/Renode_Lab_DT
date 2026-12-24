#!/usr/bin/env python3
"""Generate mutants of a scenario's reference firmware and run its trusted host suite on them.

    mutate.py SCENARIO --tree DIR [--operators ror,crp] [--limit N] [--out DIR]

Small text changes, one at a time, inside the function bodies and the numeric macros of the
pure C modules the host suite links. Four outcomes:

- stillborn   does not compile;
- equivalent  the object code at -O2 is the reference's, or that of an earlier mutant (duplicate);
- killed      the host suite fails, crashes or runs into its time limit;
- survived    the host suite passes. If gcov says the suite never ran the line, that is noted.

Only the survivors are worth a cluster run, and only those a person or a run check says matter:
a survivor is a mutant that nothing on the host sees, so a run check must.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Suite:
    """Paths are relative to the scenario tree. `mutate` is a subset of `modules`."""

    src: str
    modules: tuple[str, ...]
    tests: tuple[str, ...]
    includes: tuple[str, ...]
    mutate: tuple[str, ...]
    flags: tuple[str, ...] = ("-std=c11", "-O2")
    libs: tuple[str, ...] = ("-lm",)
    argument: str = "nonce"
    #: directory of hand-written patches, to see which lines they touch
    patches: str = ""


SUITES = {
    "underdeck": Suite(
        "reference/firmware/src", ("fusion.c", "control.c", "health.c"),
        tuple(f"trusted/native/test_{n}.c" for n in ("main", "fusion", "control", "health")),
        ("trusted/native/include", "reference/firmware/src"), ("fusion.c", "control.c", "health.c"),
        patches="trusted/mutations"),
    "pressguard": Suite(
        "reference/firmware/src",
        tuple(f"{n}.c" for n in ("pg_codec", "supervision", "inputs", "twohand", "stroke",
                                 "valvemon", "crossmon", "scan")),
        ("trusted/native/test_gate.c", "trusted/native/test_gate_ext.c"),
        ("trusted/native/include", "reference/firmware/src"),
        tuple(f"{n}.c" for n in ("pg_codec", "supervision", "inputs", "twohand", "stroke",
                                 "valvemon", "crossmon", "scan")),
        patches="trusted/tests/mutations"),
    "vangate": Suite(
        "reference/firmware/src",
        ("gw_cluster.c", "gw_doors.c", "gw_e2e.c", "gw_uds.c", "gw_isotp.c", "vg_codec.c"),
        ("trusted/native/test_vangate.c",), ("reference/firmware/include",),
        ("gw_cluster.c", "gw_doors.c", "gw_e2e.c", "gw_uds.c", "gw_isotp.c"),
        flags=("-std=c11", "-O2", "-DVG_LEVEL=2"), patches="trusted/mutations"),
    "aqualine": Suite(
        "reference/firmware/src", ("modbus.c",), ("trusted/native_test/test_modbus.c",),
        ("reference/firmware/src",), ("modbus.c",), patches="trusted/mutations"),
}

STILLBORN, EQUIVALENT, KILLED, SURVIVED = "stillborn", "equivalent", "killed", "survived"


@dataclass
class Mutant:
    file: str
    line: int
    column: int
    operator: str
    before: str
    after: str
    text: str = ""  # the whole new line
    function: str = ""
    outcome: str = ""
    covered: bool = True
    variant: int = 0  # the second replacement at the same place

    @property
    def name(self) -> str:
        return (f"{Path(self.file).stem}_{self.line}_{self.column}_{self.operator}"
                + ("b" * self.variant))


def mask(source: str) -> str:
    """The source with comments and literals blanked, same length and line breaks."""
    def blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))
    return re.sub(r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", blank, source,
                  flags=re.S)


def functions(masked: str) -> list[tuple[int, int, str]]:
    """(first body line, last line, name) of every function definition, 1-based."""
    out = []
    depth = 0
    start = 0
    name = ""
    line = 1
    head = ""
    for char in re.sub(r"^[ \t]*#(?:[^\n]*\\\n)*[^\n]*", "", masked, flags=re.M):
        if char == "{":
            if depth == 0:
                match = re.search(r"(\w+)\s*\([^;{}]*\)\s*$", head)
                name, start = (match.group(1) if match else ""), line
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                if name:
                    out.append((start, line, name))
                head = ""
        elif depth == 0:
            head = "" if char == ";" else head + char
        if char == "\n":
            line += 1
    return out


SWAPS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "ror": ((r"(?<![<>=!-])<(?![<=])", ("<=",)), (r"<=(?!=)", ("<",)), (r"(?<![<>=-])>(?![>=])", (">=",)),
            (r"(?<!>)>=", (">",)), (r"==", ("!=",)), (r"!=", ("==",))),
    "lcr": ((r"&&", ("||",)), (r"\|\|", ("&&",))),
    "aor": ((r"(?<=[\w)\]] )\+(?= )", ("-",)), (r"(?<=[\w)\]] )-(?= )", ("+",)),
            (r"\+=", ("-=",)), (r"-=", ("+=",)), (r"\+\+", ("--",)),
            (r"(?<=[\w)\]] )\*(?= )", ("/",)), (r"(?<=[\w)\]] )/(?= )", ("*",))),
    "neg": ((r"\bif \((?=.*\) \{$)", ("if (!(",)),),
}
_NUMBER = re.compile(r"(?<![\w.])(0[xX][0-9a-fA-F]+|\d+\.\d*|\.\d+|\d+)([uUlLfF]*)(?![\w.])")
_STATEMENT = re.compile(r"^\s*(?!return\b|break\b|continue\b|goto\b|case\b|default\b|else\b|const\b|static\b|"
                        r"struct\b|uint\d+_t\b|int\d*_t\b|int\b|float\b|bool\b|double\b|size_t\b|unsigned\b|char\b)"
                        r"[\w*(][^;{}]*(=|\(|\+\+|--)[^;{}]*;\s*$")


def constants(text: str, suffix: str) -> tuple[str, ...]:
    """The neighbours of a literal: one off for integers, a tenth off for floats."""
    if text.lower().startswith("0x"):
        return (hex(int(text, 16) + 1) + suffix,)
    if "." in text:
        value = float(text)
        near = [value * 0.9, value * 1.1] if value else [0.1]
        return tuple(f"{v:.6g}" + ("" if "." in f"{v:.6g}" or "e" in f"{v:.6g}" else ".0") + suffix for v in near)
    value = int(text)
    return (str(value + 1) + suffix,) + ((str(value - 1) + suffix,) if value > 0 else ())


def generate(name: str, source: str, operators: set[str]) -> list[Mutant]:
    masked = mask(source)
    lines, clean = source.split("\n"), masked.split("\n")
    where = {}
    for first, last, function in functions(masked):
        where.update({n: function for n in range(first, last + 1)})
    out: list[Mutant] = []

    def add(n: int, start: int, end: int, op: str, new: str) -> None:
        line = lines[n - 1]
        out.append(Mutant(name, n, start, op, line[start:end], new, line[:start] + new + line[end:],
                          where.get(n, "(file scope)")))

    for n, line in enumerate(clean, 1):
        macro = re.match(r"\s*#\s*define\s+\w+\s+(?=[-(\d])|\s*static const \w+ \w+ = ", line)
        if n not in where and not macro:
            continue
        if line.lstrip().startswith("#") and not macro:
            continue
        begin = macro.end() if macro else 0
        for op, rules in SWAPS.items():
            if op not in operators or macro:
                continue
            for pattern, news in rules:
                for match in re.finditer(pattern, line):
                    for new in news:
                        add(n, match.start(), match.end(), op, new)
                        if op == "neg":
                            m = out[-1]
                            m.text = m.text[:m.text.rindex(") {")] + ")) {"
        if "crp" in operators:
            for match in _NUMBER.finditer(line, begin):
                for i, new in enumerate(constants(match.group(1), match.group(2))):
                    add(n, match.start(), match.end(), "crp", new)
                    out[-1].variant = i
        whole = clean[n - 2].rstrip()[-1:] in ("", ";", "{", "}", ":") if n > 1 else True
        if "sdl" in operators and not macro and whole and _STATEMENT.match(line):
            indent = len(line) - len(line.lstrip())
            add(n, indent, len(lines[n - 1]), "sdl", ";")
        if "ret" in operators and not macro:
            for match in re.finditer(r"\breturn (true|false);", line):
                add(n, match.start(1), match.end(1), "ret", "false" if match.group(1) == "true" else "true")
    return out


OPERATORS = (*SWAPS, "crp", "sdl", "ret")


class Bench:
    """Compiles one mutated module at a time and links it with the objects of the rest."""

    def __init__(self, suite: Suite, tree: Path, work: Path, timeout: float = 20.0) -> None:
        self.suite, self.tree, self.work, self.timeout = suite, tree, work, timeout
        self.flags = [*suite.flags, "-w", "-ffunction-sections", *(f"-I{tree / i}" for i in suite.includes)]
        self.objects: dict[str, Path] = {}
        for path in (*(Path(suite.src) / m for m in suite.modules), *map(Path, suite.tests)):
            target = work / f"{path.name}.o"
            done = self.compile(tree / path, target)
            if done.returncode:
                raise RuntimeError(f"the reference does not compile: {path}: {done.stderr[:400]}")
            self.objects[path.name] = target
        self.digests = {name: digest(path) for name, path in self.objects.items()}
        if not self.passes(list(self.objects.values()), work / "reference"):
            raise RuntimeError("the reference does not pass its own host suite")

    def compile(self, source: Path, target: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["cc", *self.flags, *extra, "-c", str(source), "-o", str(target)],
                              capture_output=True, text=True, check=False)

    def passes(self, objects: list[Path], binary: Path, *extra: str) -> bool:
        linked = subprocess.run(["cc", *extra, "-o", str(binary), *map(str, objects), *self.suite.libs],
                                capture_output=True, text=True, check=False)
        if linked.returncode:
            raise RuntimeError(linked.stderr[:400])
        try:
            done = subprocess.run([str(binary), self.suite.argument], capture_output=True,
                                  timeout=self.timeout, cwd=self.work, check=False)
        except subprocess.TimeoutExpired:
            return False
        finally:
            binary.unlink(missing_ok=True)
        # aqualine's suite says "all pass"; the others print SUMMARY ... fail=0
        text = done.stdout.decode(errors="replace")
        return done.returncode == 0 and (" fail=0" in text or "all pass" in text)

    def uncovered(self) -> dict[str, set[int]]:
        """Lines of the reference the host suite never runs, by gcov."""
        area = self.work / "gcov"
        area.mkdir()
        objects = []
        for path in (*(Path(self.suite.src) / m for m in self.suite.modules), *map(Path, self.suite.tests)):
            target = area / f"{path.stem}.o"
            flags = ["--coverage", "-O0"] if path.name in self.suite.mutate else []
            self.compile(self.tree / path, target, *flags)
            objects.append(target)
        self.passes(objects, area / "covered", "--coverage")
        out: dict[str, set[int]] = {}
        for name in self.suite.mutate:
            subprocess.run(["gcov", "-o", str(area), str(area / f"{Path(name).stem}.o")], cwd=area,
                           capture_output=True, check=False)
            report = area / f"{name}.gcov"
            text = report.read_text(errors="replace") if report.is_file() else ""
            out[name] = {int(m) for m in re.findall(r"^\s*#####\*?:\s*(\d+):", text, re.M)}
        return out

    def judge(self, mutant: Mutant, seen: dict[str, str]) -> None:
        with tempfile.TemporaryDirectory(dir=self.work) as tmp:
            lines = (self.tree / self.suite.src / mutant.file).read_text().split("\n")
            lines[mutant.line - 1] = mutant.text
            source = Path(tmp) / mutant.file
            source.write_text("\n".join(lines))
            target = Path(tmp) / "mutant.o"
            if self.compile(source, target, f"-I{self.tree / self.suite.src}").returncode:
                mutant.outcome = STILLBORN
                return
            code = digest(target)
            first = seen.setdefault(code, mutant.name)
            if code == self.digests[mutant.file] or first != mutant.name:
                mutant.outcome = EQUIVALENT
                return
            objects = [target if name == mutant.file else path for name, path in self.objects.items()]
            mutant.outcome = SURVIVED if self.passes(objects, Path(tmp) / "t") else KILLED


def digest(obj: Path) -> str:
    """Hash of code and data of an object file, without the symbols that name the source file."""
    with tempfile.NamedTemporaryFile() as bare:
        subprocess.run(["strip", "--strip-debug", "-R", ".comment", "-R", ".note.gnu.property",
                        "-o", bare.name, str(obj)], check=True)
        text = subprocess.run(["objdump", "-s", "-r", "-d", bare.name], capture_output=True, text=True,
                              check=True).stdout
    return hashlib.sha256(text.split("\n", 3)[-1].encode()).hexdigest()


def patched_lines(tree: Path, suite: Suite) -> dict[str, set[int]]:
    """Reference lines the hand-written patches remove or change, by module."""
    out: dict[str, set[int]] = defaultdict(set)
    for patch in sorted((tree / suite.patches).glob("*.patch")) if suite.patches else []:
        name, now = "", 0
        for text in patch.read_text(errors="replace").splitlines():
            if text.startswith("--- "):
                name = Path(text.split()[1]).name
            elif match := re.match(r"@@ -(\d+)", text):
                now = int(match.group(1))
            elif text.startswith("-"):
                out[name].add(now)
                now += 1
            elif text.startswith("+"):
                out[name].update((now - 1, now))
            elif text.startswith((" ", "")):
                now += 1
    return out


def patch_text(tree: Path, suite: Suite, mutant: Mutant) -> str:
    path = f"{suite.src}/{mutant.file}"
    old = (tree / path).read_text().split("\n")
    new = list(old)
    new[mutant.line - 1] = mutant.text
    return "".join(line + ("" if line.endswith("\n") else "\n") for line in difflib.unified_diff(
        old, new, f"a/{path}", f"b/{path}", lineterm=""))


def run(suite: Suite, tree: Path, operators: set[str], limit: int = 0,
        jobs: int = os.cpu_count() or 2) -> list[Mutant]:
    mutants: list[Mutant] = []
    for name in suite.mutate:
        mutants += generate(name, (tree / suite.src / name).read_text(), operators)
    if limit and len(mutants) > limit:  # an even sample keeps every module and operator in it
        mutants = [mutants[i * len(mutants) // limit] for i in range(limit)]
    with tempfile.TemporaryDirectory(prefix="qa-mutate-") as tmp:
        bench = Bench(suite, tree.resolve(), Path(tmp))
        dark = bench.uncovered()
        seen: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(lambda m: bench.judge(m, seen), mutants))
    for m in mutants:
        m.covered = m.line not in dark[m.file]
    return mutants


def render(name: str, commit: str, mutants: list[Mutant], touched: dict[str, set[int]]) -> str:
    total = Counter(m.outcome for m in mutants)
    judged = total[KILLED] + total[SURVIVED]
    lines = [f"# Generated mutants: {name}", "",
             f"Reference `{commit}`, trusted host suite. {len(mutants)} mutants: {total[STILLBORN]} do not compile, "
             f"{total[EQUIVALENT]} have the object code of the reference or of another mutant, {judged} judged: "
             f"{total[KILLED]} killed, {total[SURVIVED]} survived "
             f"(score {100 * total[KILLED] / max(judged, 1):.0f} %). Of the survivors "
             f"{sum(m.operator != 'crp' for m in mutants if m.outcome == SURVIVED)} change the logic and the rest a constant.", "",
             "| Function | Judged | Survived | On lines the suite never runs | Hand-written mutants touch it |",
             "|---|---|---|---|---|"]
    by_function: dict[tuple[str, str], list[Mutant]] = defaultdict(list)
    for m in mutants:
        if m.outcome in (KILLED, SURVIVED):
            by_function[(m.file, m.function)].append(m)
    def near(m: Mutant) -> bool:
        return m.line in touched.get(m.file, set())
    ranked = sorted(by_function.items(), key=lambda kv: -sum(m.outcome == SURVIVED for m in kv[1]))
    for (file, function), group in ranked:
        alive = [m for m in group if m.outcome == SURVIVED]
        lines.append(f"| `{file}` {function} | {len(group)} | {len(alive)} | "
                     f"{sum(not m.covered for m in alive)} | {'yes' if any(near(m) for m in group) else 'no'} |")
    lines += ["", "## Survivors", "", "| Mutant | Function | Change | Line after the change |", "|---|---|---|---|"]
    # logic first: a constant that moves by one step is often inside the tolerance on purpose
    for m in sorted(mutants, key=lambda m: m.operator == "crp"):
        if m.outcome == SURVIVED:
            text = " ".join(m.text.split()).replace("|", "\\|")
            change = f"`{m.before.strip()[:40]}` to `{m.after}`".replace("|", "\\|")
            lines.append(f"| {m.name}{'' if m.covered else ' (never run)'} | {m.function} | {change} | `{text[:110]}` |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=sorted(SUITES))
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--commit", default="?")
    parser.add_argument("--operators", default=",".join(OPERATORS))
    parser.add_argument("--limit", type=int, default=0, help="judge an even sample of this many mutants")
    parser.add_argument("--patches", type=Path, help="write each survivor as a patch into this directory")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    suite = SUITES[args.scenario]
    operators = set(args.operators.split(","))
    if operators - set(OPERATORS):
        parser.error(f"unknown operators: {', '.join(sorted(operators - set(OPERATORS)))}")
    if shutil.which("cc") is None or shutil.which("gcov") is None:
        print("mutate: needs cc and gcov on this machine", file=sys.stderr)
        return 3
    mutants = run(suite, args.tree, operators, args.limit)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"mutants-{args.scenario}.md").write_text(
        render(args.scenario, args.commit, mutants, patched_lines(args.tree, suite)), encoding="utf-8")
    (args.out / f"mutants-{args.scenario}.json").write_text(json.dumps(
        [asdict(m) for m in mutants if m.outcome == SURVIVED], indent=1) + "\n", encoding="utf-8")
    if args.patches:
        args.patches.mkdir(parents=True, exist_ok=True)
        for m in mutants:
            if m.outcome == SURVIVED:
                (args.patches / f"{m.name}.patch").write_text(patch_text(args.tree, suite, m), encoding="utf-8")
    print(f"{args.scenario}: " + ", ".join(f"{v} {k}" for k, v in Counter(m.outcome for m in mutants).items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
