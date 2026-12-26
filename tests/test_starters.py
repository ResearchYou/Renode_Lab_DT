"""The starters of both levels: given files, TODO shape, no answer in the participant tree, size."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

import mutant_tree
import task_size

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "docker" / "Dockerfile"
GIVEN = ROOT / "given"
KEYWORDS = {"if", "while", "for", "switch", "return", "sizeof", "else", "do"}

L1_FUNCTIONS = ["mbap_parse", "mbap_build", "crc16_modbus", "rtu_build", "rtu_rx_byte", "rtu_rx_done",
                "rtu_check", "transact", "answer_exception", "gateway_run"]
L2_FUNCTIONS = ["serve", "transact", "gateway_run"]


def functions(path: Path) -> dict[str, str]:
    """{name: normalised body} of the C function definitions in path (comments and blanks gone)."""
    text = re.sub(r"/\*.*?\*/", " ", path.read_text(), flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    out = {}
    for match in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{", text):
        name = match[1]
        if name in KEYWORDS:
            continue
        depth, i = 0, match.end() - 1
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        out[name] = " ".join(text[match.end() - 1:i + 1].split())
    return out


def participant_sources(level: int) -> dict[str, Path]:
    """The files that reach the participant of one image, read from the Dockerfile's COPY lines.

    harness/ is root-only (chmod go-rwx), so the participant sees: firmware/ after the level's
    firmware is moved in, renode/, scripts/, and the statement (problem_seed/).
    """
    text = DOCKERFILE.read_text()
    copies = {}
    for line in text.splitlines():
        if line.startswith("COPY "):
            parts = line.split()[1:]
            source, dest = parts[-2], parts[-1]
            copies[source.replace("${LAB_LEVEL}", str(level))] = dest
    assert "levels/%d/" % level in copies and "firmware/" in copies and "ide/problem/" in copies
    assert copies["renode/README.md"] == "renode/README.md"
    assert copies["docker/scripts/entrypoint.sh"] == "scripts/"
    assert copies["trusted/tools/"] .startswith("harness/")
    seed = ROOT / "levels" / str(level) / "firmware"
    starter = seed if seed.is_dir() else ROOT / "firmware"
    out: dict[str, Path] = {}
    for path in starter.rglob("*"):
        if path.is_file():
            out["firmware/" + path.relative_to(starter).as_posix()] = path
    out["renode/README.md"] = ROOT / "renode" / "README.md"
    out["scripts/entrypoint.sh"] = ROOT / "docker" / "scripts" / "entrypoint.sh"
    statement = ROOT / ("ide/problem/problem.md" if level == 1 else "levels/2/problem/problem.md")
    out["problem_seed/problem.md"] = statement
    return out


@pytest.mark.parametrize("tree", ["firmware", "levels/2/firmware"])
def test_the_given_files_are_the_given_ones(tree):
    for path in GIVEN.rglob("*"):
        if path.is_file():
            rel = path.relative_to(GIVEN)
            assert (ROOT / tree / rel).read_bytes() == path.read_bytes(), rel


def test_level_1_starter_is_one_client_always_0b_and_compiles(tmp_path):
    path = ROOT / "firmware" / "src" / "gateway.c"
    text = path.read_text()
    assert "0x0B" in text
    assert "zsock_accept" in text and "zsock_recv" in text
    # one client, blocking accept and recv: no poll, no client array or struct, no helpers
    assert "zsock_poll" not in text
    assert not re.search(r"\bstruct\s+client\b", text)
    assert not re.search(r"\bclients?\s*\[", text)
    assert set(functions(path)) == {"gateway_run", "transact", "answer_exception"}
    non_blank = [line for line in text.splitlines() if line.strip()]
    assert len(non_blank) <= 70, len(non_blank)
    # the quick-check program compiles and links against the starter's stub modules
    done = subprocess.run(["bash", str(ROOT / "firmware" / "tests" / "run.sh")],
                          capture_output=True, text=True, cwd=ROOT / "firmware",
                          env={**__import__("os").environ, "TMPDIR": str(tmp_path)})
    assert done.returncode == 1 and "sample(s) failed" in done.stdout


def test_level_2_starter_is_the_level_1_reference_with_todo_notes():
    l1 = ROOT / "reference" / "level1" / "src"
    l2 = ROOT / "levels" / "2" / "firmware" / "src"
    for name in ("mbap.c", "rtu.c", "rtu_rx.h"):
        assert (l2 / name).read_bytes() == (l1 / name).read_bytes(), name
    a, b = functions(l2 / "gateway.c"), functions(l1 / "gateway.c")
    assert a.keys() == b.keys()
    assert all(a[name] == b[name] for name in a), "the level 2 starter changed a function body"
    assert (l2 / "gateway.c").read_text().count("TODO ") == 5


def test_every_todo_is_numbered_once_per_level_and_the_numbers_are_contiguous():
    def numbers(root: Path) -> list[int]:
        found = []
        for path in sorted((root / "src").glob("*.[ch]")):
            found += [int(n) for n in re.findall(r"TODO (\d+)", path.read_text())]
        return sorted(found)
    l1 = numbers(ROOT / "firmware")
    l2 = numbers(ROOT / "levels" / "2" / "firmware")
    assert set(l1) == set(range(1, 12)), l1
    assert set(l2) == set(range(12, 17)), l2


def forbidden_trees(scratch: Path) -> list[tuple[int, Path]]:
    """Every reference, accepted and patched-mutant tree, with its level."""
    trees = [(1, ROOT / "reference" / "level1"), (2, ROOT / "reference" / "level2")]
    trees += [(2 if p.name.startswith("l2_") else 1, p) for p in sorted(ROOT.joinpath("accepted").iterdir())]
    for directory in (ROOT / "trusted" / "mutations", ROOT / "trusted" / "mutations" / "l2"):
        for patch in sorted(directory.glob("*.patch")):
            out = scratch / f"{patch.parent.name}-{patch.stem}"
            assert mutant_tree.main([patch.stem, str(out)]) == 0, patch.stem
            trees.append((2 if patch.parent.name == "l2" else 1, out))
    return trees


def normalised_lines(path: Path) -> list[str]:
    """Non-blank, comment-free, non-brace lines, whitespace collapsed."""
    text = re.sub(r"/\*.*?\*/", " ", path.read_text(), flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    out = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if not line or line in ("{", "}", "};"):
            continue
        out.append(line)
    return out


def line_runs(lines: list[str], length: int = 5) -> set[tuple[str, ...]]:
    return {tuple(lines[i:i + length]) for i in range(len(lines) - length + 1)}


@pytest.fixture(scope="module")
def all_forbidden(tmp_path_factory):
    return forbidden_trees(tmp_path_factory.mktemp("trees"))


@pytest.mark.parametrize("level", [1, 2])
def test_no_participant_file_contains_a_reference_function_body(level, all_forbidden):
    sources = participant_sources(level)
    code = {name: path for name, path in sources.items()
            if name.startswith("firmware/src/") and path.suffix in (".c", ".h")}
    functions_written = L1_FUNCTIONS if level == 1 else L2_FUNCTIONS
    bodies = {}
    for name, path in code.items():
        for func, body in functions(path).items():
            bodies.setdefault(func, []).append((name, body))
    for func in functions_written:
        assert func in bodies, (level, func)
    for tree_level, tree in all_forbidden:
        if tree_level != level:
            continue
        for path in sorted((tree / "src").glob("*.[ch]")):
            for func, body in functions(path).items():
                if func not in functions_written:
                    continue
                for name, own in bodies.get(func, []):
                    assert own != body, f"level {level}: {name} {func} is the body in {tree.name}"


@pytest.mark.parametrize("level", [1, 2])
def test_no_participant_file_contains_a_run_of_five_reference_lines(level, all_forbidden):
    """A starter must not share five consecutive normalised code lines with any answer tree.

    Level 2 starts from the finished level 1 solution: its starter is reference/level1 (also
    accepted/poll_200, byte for byte) with TODO comments only, so it is that tree by design;
    the same inherited lines in trees derived from it are allowed too.
    """
    sources = participant_sources(level)
    code = {name: path for name, path in sources.items()
            if name.startswith("firmware/src/") and path.suffix in (".c", ".h")}
    inherited = set()
    if level == 2:
        # reference/level1 and accepted/poll_200 are the level 2 starter by design.
        for tree in (ROOT / "reference" / "level1", ROOT / "accepted" / "poll_200"):
            for path in sorted((tree / "src").glob("*.[ch]")):
                inherited |= line_runs(normalised_lines(path))
    for name, path in sorted(code.items()):
        own = line_runs(normalised_lines(path))
        shared = own & inherited if level == 2 else set()
        for _tree_level, tree in all_forbidden:
            if level == 2 and tree in (ROOT / "reference" / "level1", ROOT / "accepted" / "poll_200"):
                continue
            for other in sorted((tree / "src").glob("*.[ch]")):
                common = (own & line_runs(normalised_lines(other))) - shared
                assert not common, (f"level {level}: {name} shares {len(common)} five-line run(s) "
                                    f"with {tree.name}/{other.name}: {sorted(common)[0]}")


def test_typed_lines_are_under_the_limits(tmp_path):
    result = task_size.measure(tmp_path)
    assert 180 <= result[1]["typed"] <= 250, result[1]
    assert 0 < result[2]["typed"] <= 450, result[2]
