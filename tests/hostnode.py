"""Runs the C source of a trusted node on the host, on the virtual clock of tests/host."""

import subprocess
from pathlib import Path

from gen_resc import write_headers

ROOT = Path(__file__).resolve().parents[1]


def run_node(node, plan, frames, tmp_path):
    """The node's log lines; ``frames``: (ms, id, 8 or fewer data bytes[, flags]) in any order."""
    write_headers(plan, tmp_path)
    exe = tmp_path / f"{node}-{plan.seed}-{plan.level}"
    if not exe.exists():
        _compile(node, exe, tmp_path)
    text = "".join(f"{f[0]} {f[1]:x} {f[3] if len(f) > 3 else 0} {bytes(f[2]).hex()}\n"
                   for f in sorted(frames, key=lambda f: f[0]))
    return subprocess.run([exe], input=text, capture_output=True, text=True, check=True,
                          timeout=60).stdout.splitlines()


def _compile(node, exe, tmp_path):
    subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Werror", "-fsanitize=undefined",
                    "-fno-sanitize-recover", "-I", ROOT / "tests/host/include",
                    "-I", tmp_path / "plan" / node, ROOT / f"trusted/node/{node}/src/main.c",
                    ROOT / "tests/host/fake_zephyr.c", "-o", exe], check=True)


def switch(ms, bits):
    return ms, 0x200, bytes([bits, 0, 0, 0, 0, 0, 0, 0])
