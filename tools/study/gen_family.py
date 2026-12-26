#!/usr/bin/env python3
"""Generate the 15-member (KP_V, U_HOVER_FF) gain-pair firmware family from a base tree.

Usage: gen_family.py BASE_FIRMWARE_DIR OUT_DIR [--kp 0.35,0.70,1.00]
                    [--ff 0.53,0.57,0.60,0.65,0.70]

Each copy is BASE_FIRMWARE_DIR with src/control.c's KP_V and U_HOVER_FF
defines set to the member's values; KI_V and every other line stay from the base.
Writes one directory per pair named fam-<kp:.2f>-<ff:.2f> under OUT_DIR.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

DEFAULT_KP = "0.35,0.70,1.00"
DEFAULT_FF = "0.53,0.57,0.60,0.65,0.70"


def patch_control_text(text: str, kp: float, ff: float) -> str:
    updates = {"KP_V": f"{kp:.2f}f", "U_HOVER_FF": f"{ff:.2f}f"}
    out = text
    for macro, value in updates.items():
        pattern = re.compile(rf"^(\s*#define\s+{macro}\s+)([^\s/]+)(.*)$", re.MULTILINE)
        out, count = pattern.subn(lambda m: f"{m.group(1)}{value}{m.group(3)}", out)
        if count == 0:
            raise ValueError(f"no #define for {macro}")
    return out


def generate(base: Path, out_dir: Path, kps, ffs) -> list[Path]:
    base = Path(base)
    out_dir = Path(out_dir)
    control = base / "src" / "control.c"
    src_text = control.read_text()
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for kp in kps:
        for ff in ffs:
            dest = out_dir / f"fam-{kp:.2f}-{ff:.2f}"
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(base, dest)
            (dest / "src" / "control.c").write_text(
                patch_control_text(src_text, kp, ff))
            made.append(dest)
    return made


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--kp", default=DEFAULT_KP)
    ap.add_argument("--ff", default=DEFAULT_FF)
    args = ap.parse_args(argv)
    kps = [float(x) for x in args.kp.split(",")]
    ffs = [float(x) for x in args.ff.split(",")]
    made = generate(args.base, args.out_dir, kps, ffs)
    for dest in made:
        print(dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())