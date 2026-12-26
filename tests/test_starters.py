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
    text = (ROOT / "firmware" / "src" / "gateway.c").read_text()
    assert re.search(r"#define CLIENTS 1\b", text)
    assert "0x0B" in text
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


def forbidden_trees(level: int, scratch: Path) -> list[Path]:
    trees = [ROOT / "reference" / f"level{level}"]
    if level == 1:
        trees += sorted(ROOT.joinpath("accepted").iterdir())
    else:
        trees += [p for p in sorted(ROOT.joinpath("accepted").iterdir()) if p.name.startswith("l2_")]
    for directory in (ROOT / "trusted" / "mutations", ROOT / "trusted" / "mutations" / "l2"):
        for patch in sorted(directory.glob("*.patch")):
            if (level == 2) != (patch.parent.name == "l2"):
                continue
            out = scratch / patch.stem
            assert mutant_tree.main([patch.stem, str(out)]) == 0, patch.stem
            trees.append(out)
    return trees


@pytest.mark.parametrize("level,functions_written", [(1, L1_FUNCTIONS), (2, L2_FUNCTIONS)])
def test_no_participant_file_contains_a_reference_function_body(level, functions_written, tmp_path):
    sources = participant_sources(level)
    code = {name: path for name, path in sources.items()
            if name.startswith("firmware/src/") and path.suffix in (".c", ".h")}
    bodies = {}
    for name, path in code.items():
        for func, body in functions(path).items():
            bodies.setdefault(func, []).append((name, body))
    for func in functions_written:
        assert func in bodies, (level, func)
    for tree in forbidden_trees(level, tmp_path / f"trees{level}"):
        for path in sorted((tree / "src").glob("*.[ch]")):
            for func, body in functions(path).items():
                if func not in functions_written:
                    continue
                for name, own in bodies.get(func, []):
                    assert own != body, f"level {level}: {name} {func} is the body in {tree.relative_to(ROOT)}"


def test_typed_lines_are_under_the_limits(tmp_path):
    result = task_size.measure(tmp_path)
    assert result[1]["typed"] <= 250 and result[2]["typed"] <= 450
    assert result[1]["typed"] > 0 and result[2]["typed"] > 0
