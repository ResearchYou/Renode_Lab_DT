#!/usr/bin/env python3
"""Edit labkit/resc.py in an image so Resc.mach_create can use a per-machine clock.

With LABKIT_CLOCK=own, the first mach_create emits
    include @/opt/labkit/labkit/OwnClock.cs
and every mach_create emits
    emulation CreateMachineWithClock "<name>"
followed by mach set "<name>" (mach create selects the new machine, the C# call does not;
GridSync gs07 relies on that: 29 Dec, its own row stopped at "No such command or device: machine"),
instead of mach create.  With any other value the generated script is unchanged.
Exits non-zero when the expected line is not present exactly once.
"""
from __future__ import annotations

import os
import sys

EXPECTED = '        self._lines.append(f\'mach create "{name}"\')\n'
REPLACEMENT = (
    '        if os.environ.get("LABKIT_CLOCK") == "own":\n'
    '            if not getattr(self, "_oc_included", False):\n'
    '                self._lines.append("include @/opt/labkit/labkit/OwnClock.cs")\n'
    '                self._oc_included = True\n'
    '            self._lines.append(f\'emulation CreateMachineWithClock "{name}"\')\n'
    '            self._lines.append(f\'mach set "{name}"\')\n'
    '        else:\n'
    '            self._lines.append(f\'mach create "{name}"\')\n'
)


def main(argv: list[str]) -> int:
    path = argv[1] if len(argv) > 1 else "/opt/labkit/labkit/resc.py"
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    count = text.count(EXPECTED)
    if count != 1:
        sys.stderr.write(f"ownclock_kit: expected line occurs {count} times in {path}, not once\n")
        return 1
    if "\nimport os\n" not in "\n" + text:
        sys.stderr.write(f"ownclock_kit: import os not found in {path}\n")
        return 1
    new = text.replace(EXPECTED, REPLACEMENT, 1)
    mode = os.stat(path).st_mode
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    os.chmod(path, mode & 0o7777)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
