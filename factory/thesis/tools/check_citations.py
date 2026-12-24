#!/usr/bin/env python3
"""Check that every citation of the thesis has a BibTeX entry and an evidence record.

Usage: check_citations.py [THESIS_DIR]

Exit code 1 when a cited key has no entry or no record with a quote, when an entry and a record do
not match, or when an entry is never cited. Open `[CITE: ...]` marks are listed, not failed.
"""

import re
import sys
from pathlib import Path

KEY = re.compile(r"\[@([A-Za-z0-9_-]+)\]")
ENTRY = re.compile(r"^@\w+\{([^,\s]+),", re.M)
RECORD = re.compile(r"^### `([^`]+)`$", re.M)
OPEN = re.compile(r"`\[CITE: ([^\]]+)\]`")


def quoted_records(text: str) -> tuple[list[str], set[str]]:
    """Return all record keys, and the keys whose record holds at least one quote."""
    parts = RECORD.split(re.split(r"^## Not verified", text, flags=re.M)[0])
    keys = parts[1::2]
    return keys, {k for k, body in zip(keys, parts[2::2]) if re.search(r"^- “.+”", body, re.M)}


def check(folder: Path) -> tuple[list[str], list[str], int]:
    """Return the errors, the open marks and the number of distinct cited keys."""
    entries = ENTRY.findall((folder / "references.bib").read_text())
    records, quoted = quoted_records((folder / "references-evidence.md").read_text())
    errors, marks, cited = [], [], set()
    for name, keys in (("references.bib", entries), ("references-evidence.md", records)):
        errors += [f"{name}: {k} appears twice" for k in sorted({k for k in keys if keys.count(k) > 1})]
    for page in sorted(folder.glob("*.md")):
        if page.name == "references-evidence.md":
            continue
        text = page.read_text()
        marks += [f"{page.name}: {m}" for m in OPEN.findall(text)]
        for key in sorted(set(KEY.findall(text))):
            cited.add(key)
            if key not in entries:
                errors.append(f"{page.name}: {key} has no entry in references.bib")
            if key not in quoted:
                errors.append(f"{page.name}: {key} has no evidence record with a quote")
    errors += [f"{k}: entry without record" for k in sorted(set(entries) - set(records))]
    errors += [f"{k}: record without entry" for k in sorted(set(records) - set(entries))]
    errors += [f"{k}: never cited" for k in sorted(set(entries) - cited)]
    return errors, marks, len(cited)


def main(argv: list[str]) -> int:
    folder = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[1]
    errors, marks, cited = check(folder)
    for line in errors:
        print("ERROR", line)
    for line in marks:
        print("OPEN ", line)
    print(f"{cited} keys cited, {len(errors)} errors, {len(marks)} open marks")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
