#!/usr/bin/env python3
"""Content-hash cache key for the trusted gateway/raider ELFs (sp12 Part 2)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def key(trusted: Path, name: str) -> str:
    h = hashlib.sha256()
    for base in (trusted / "common", trusted / name):
        for path in sorted(base.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            h.update(str(path.relative_to(trusted)).encode())
            h.update(b"\0")
            h.update(path.read_bytes())
    return h.hexdigest()[:16]


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] != "key":
        print("usage: trusted_cache.py key TRUSTED NAME", file=sys.stderr)
        return 2
    print(key(Path(sys.argv[2]), sys.argv[3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
