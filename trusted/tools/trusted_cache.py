#!/usr/bin/env python3
"""Content-hash cache key for the trusted gateway/raider ELFs (sp12 Part 2)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def _hash_dirs(root: Path, rels: list[str]) -> str:
    h = hashlib.sha256()
    for rel in rels:
        base = root / rel
        for path in sorted(base.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            h.update(str(path.relative_to(root)).encode())
            h.update(b"\0")
            h.update(path.read_bytes())
    return h.hexdigest()[:16]


def key(trusted: Path, name: str) -> str:
    return _hash_dirs(trusted, ["common", name])


def appkey(root: Path) -> str:
    return _hash_dirs(root, ["reference/station/app", "reference/station/bootloader",
                             "trusted/common"])


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "key":
        print(key(Path(sys.argv[2]), sys.argv[3]))
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "appkey":
        print(appkey(Path(sys.argv[2])))
        return 0
    print("usage: trusted_cache.py key TRUSTED NAME | appkey ROOT", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
