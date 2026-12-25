"""One graded run on this host: the real run_lab.py and the real sandbox, without Renode.

    unshare --map-root-user --map-auto --pid --fork --mount-proc \
        python3 graded.py FIRMWARE_DIR LEVEL OUTPUT_DIR

Two programs are stand-ins: arm-none-eabi-gcc writes an empty ELF of the right layout, and
renode runs the native twin of the same sources. Everything between them is what the image
runs: participant user, build log, ELF check, comparison of the trusted files, draw, judge.
Needs LABKIT=<directory above labkit/>. GRADED_TAMPER=1 changes a trusted file during the build;
GRADED_BUDGET sets the processor budget; GRADED_END see fake_renode.py.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "harness"), os.environ["LABKIT"]]

import run_lab  # noqa: E402

GCC = """#!/usr/bin/python3 -I
import struct, sys
out = sys.argv[sys.argv.index("-o") + 1]
head = b"\\x7fELF\\x01\\x01\\x01" + bytes(9) + struct.pack(
    "<HHIIIIIHHHHHH", 2, 40, 1, 0x08000001, 52, 0, 0, 52, 32, 1, 0, 0, 0)
open(out, "wb").write(head + struct.pack("<8I", 1, 0, 0x08000000, 0x08000000, 84, 84, 5, 4))
"""


def executable(path: Path, text: str) -> None:
    path.write_text(text, encoding="ascii")
    path.chmod(0o755)


def main() -> int:
    firmware, level, keep = Path(sys.argv[1]).resolve(), int(sys.argv[2]), Path(sys.argv[3])
    top = Path(tempfile.mkdtemp(prefix="yk-graded-"))
    top.chmod(0o755)
    try:
        places = run_lab.Places(top / "workspace", top / "run", top / "labkit", top / "renode")
        for folder in (places.workspace / "scripts", places.renode, top / "bin"):
            folder.mkdir(parents=True)
        shutil.copytree(ROOT / "harness", places.harness, ignore=shutil.ignore_patterns("__pycache__"))
        places.harness.chmod(0o700)
        shutil.copytree(Path(os.environ["LABKIT"]) / "labkit", places.labkit)
        shutil.copytree(firmware, places.workspace / "firmware")
        executable(places.workspace / "scripts/entrypoint.sh", "#!/bin/sh\n")
        executable(top / "bin/arm-none-eabi-gcc", GCC)
        executable(top / "bin/arm-none-eabi-size", "#!/bin/sh\n")
        executable(top / "bin/renode", f'#!/bin/sh\nexec {sys.executable} {HERE}/fake_renode.py "$@"\n')
        os.environ["PATH"] = f"{top}/bin:/usr/bin:/bin"
        os.environ.update(YK_FIRMWARE=str(firmware), YK_OUTPUT=str(places.output))

        class Tampered(run_lab.Sandbox):
            def run(self, *args, **kwargs):
                (places.workspace / "scripts/entrypoint.sh").write_text("exit 0\n")
                return super().run(*args, **kwargs)

        if os.environ.get("GRADED_BUDGET"):
            run_lab.cpu_budget_s = lambda _planned_s: float(os.environ["GRADED_BUDGET"])
        box = Tampered if os.environ.get("GRADED_TAMPER") else run_lab.Sandbox
        code = run_lab.run(level, places, box)
        shutil.copytree(places.output, keep, dirs_exist_ok=True)
        return code
    finally:
        shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
