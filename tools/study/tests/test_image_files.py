"""What is under trusted/ is the graded run, or is named here with its reason.

The Dockerfile copies trusted/ whole, so a study tool left there ships in the image.
Every Python file under trusted/ must be imported, directly or not, by what the entrypoint runs.
"""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TRUSTED = ROOT / "trusted"
# Python files kept under trusted/ that the entrypoint does not import, with the reason.
NOT_IMPORTED = {}


def local_modules():
    return {path.stem: path for path in TRUSTED.rglob("*.py") if "__pycache__" not in path.parts}


def entry_file():
    text = (ROOT / "docker" / "scripts" / "entrypoint.sh").read_text()
    found = re.search(r"python3 -P /workspace/(trusted/tools/evaluate\.py)", text)
    assert found, "entrypoint.sh does not run trusted/tools/evaluate.py"
    return ROOT / found.group(1)


def imported_names(path):
    tree = ast.parse(path.read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_every_python_file_under_trusted_is_part_of_the_graded_run():
    modules = local_modules()
    seen, todo = set(), [entry_file()]
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for name in imported_names(path):
            if name in modules and modules[name] not in seen:
                todo.append(modules[name])
    unreached = {path.relative_to(ROOT).as_posix() for path in modules.values()} - {
        path.relative_to(ROOT).as_posix() for path in seen} - set(NOT_IMPORTED)
    assert not unreached, f"not imported by the graded run and not on the list: {sorted(unreached)}"
