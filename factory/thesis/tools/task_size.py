#!/usr/bin/env python3
"""Changed lines from starter to reference, per scenario and commit.

    task_size.py [--repo DIR] [--out FILE]

The size of a task is the number of added plus removed non-blank lines between the starter
tree and the reference tree of one commit (`git diff <commit>:<starter>
<commit>:<reference>`), without tests/ and without files only the starter has.
The commits below are the ones the persona images and the measurement of 24 December were
built from, as the round READMEs and the ledger name them; the counts are always computed.
`image` is the tag that joins a row to a persona round (empty: no round on that tree).
"""

from __future__ import annotations

import argparse
import csv
import io
import subprocess
import sys
from pathlib import Path

# scenario, image tag, planned minutes of its persona round (0: none), commit, starter path,
# reference path, note
TREES = [
    ("aqualine", "aql10", 150, "4f26b51", "firmware", "reference/firmware", "round 3"),
    ("aqualine", "aql13c", 150, "65f28b2", "firmware", "reference/firmware", "round 4"),
    ("aqualine", "aql15", 150, "e217f1d", "firmware", "reference/firmware", "round 5; 24 Dec"),
    ("ghosttag", "r7fix", 480, "470fcf3", "firmware", "reference/firmware", "round 8"),
    ("ghosttag", "gt17", 480, "84152f4", "firmware", "reference/firmware", "round 11"),
    ("ghosttag", "gt18", 480, "90651a8", "firmware", "reference/firmware", "round 12"),
    ("ghosttag", "gt19", 480, "605cb65", "firmware", "reference/firmware", "round 13"),
    ("ghosttag", "gt20", 480, "c7ca7df", "firmware", "reference/firmware", "round 14; 24 Dec"),
    ("halo", "", 0, "ab00040", "firmware", "reference/firmware", "image hc06-l1; both levels"),
    ("halo", "", 0, "2ab4e44", "firmware", "reference/firmware", "image hc12-l1; both levels"),
    ("halo", "hc12-l2", 180, "2ab4e44", "firmware", "reference/firmware", "round 3"),
    ("halo", "", 0, "7ac2526", "firmware", "reference/firmware", "24 Dec"),
    ("pressguard", "ps10", 240, "1e0a184", "firmware", "reference/firmware", "round 1; 24 Dec"),
    ("pressguard", "", 0, "bc80d7e", "firmware_l1", "reference/firmware", "level 1 of ps11"),
    ("quakenet", "qn06", 240, "b69876c", "firmware", "reference/station", "round 1"),
    ("quakenet", "qn07", 240, "09be3d5", "firmware", "reference/station", "round 2; 24 Dec"),
    ("underdeck", "qd05", 180, "bb97c4a", "firmware", "reference/firmware", "round 1"),
    ("underdeck", "", 0, "d929465", "firmware", "reference/firmware", "24 Dec"),
    ("vangate", "", 0, "00a96fc", "firmware", "reference/firmware", "level 2; 24 Dec"),
    ("vangate", "", 0, "67d749e", "firmware-l1", "reference/firmware", "level 1 of vg05"),
    ("voltchain", "bms09k", 240, "88d5483", "firmware", "reference/firmware", "round 1"),
    ("voltchain", "", 0, "1e3ad35", "firmware", "reference/firmware", "24 Dec"),
    ("yubikey", "l3", 60, "ca85de7", "firmware", "reference/firmware", "round 4"),
    ("yubikey", "l3b", 60, "7fadfab", "firmware", "reference/firmware", "round 5"),
    ("yubikey", "yk08", 60, "ce321a3", "firmware", "reference/firmware", "round 8"),
    ("yubikey", "yk09", 60, "864e5f1", "firmware", "reference/firmware", "round 9"),
    ("yubikey", "", 0, "22c6f64", "firmware", "reference/firmware", "24 Dec"),
]

FIELDS = ("scenario", "image", "planned_minutes", "commit", "starter", "reference",
          "files", "added", "removed", "changed", "task_lines", "note")


def parse_diff(text: str) -> dict[str, int]:
    """Count non-blank changed lines of a unified diff.

    `changed` leaves out files that exist only in the starter: a participant does not write
    them. `task_lines` also leaves out tests/, which a participant need not touch.
    """
    count = {"files": 0, "added": 0, "removed": 0, "task_lines": 0}
    in_tests = skip = in_hunk = False
    for line in text.splitlines():
        if line.startswith("diff --git "):
            in_tests, skip, in_hunk = "/tests/" in line, False, False
            count["files"] += 1
        elif line.startswith("deleted file mode"):
            skip = True
            count["files"] -= 1
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and not skip and line[:1] in ("+", "-") and line[1:].strip():
            count["added" if line[0] == "+" else "removed"] += 1
            count["task_lines"] += not in_tests
    count["changed"] = count["added"] + count["removed"]
    return count


def measure(repo: Path, commit: str, starter: str, reference: str) -> dict[str, int]:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "diff.algorithm=myers", "diff", "--no-renames",
         "--no-color", "--no-ext-diff", f"{commit}:{starter}", f"{commit}:{reference}"],
        capture_output=True, text=True, check=True)
    return parse_diff(done.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, help="write the CSV here instead of stdout")
    args = parser.parse_args()
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(FIELDS)
    for scenario, image, planned, commit, starter, reference, note in TREES:
        n = measure(args.repo, commit, starter, reference)
        writer.writerow([scenario, image, planned or "", commit, starter, reference, n["files"],
                         n["added"], n["removed"], n["changed"], n["task_lines"], note])
    if args.out:
        args.out.write_text(buffer.getvalue(), encoding="utf-8")
    else:
        sys.stdout.write(buffer.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
