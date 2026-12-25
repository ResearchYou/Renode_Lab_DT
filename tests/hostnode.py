"""Runs the C source of a trusted node on the host, on the virtual clock of tests/host. The node gets
its plan as the same binary page that gen_resc.py loads into the Renode machine."""

import os
import subprocess
from pathlib import Path

import plan_page

ROOT = Path(__file__).resolve().parents[1]
PAGES = {"bus": plan_page.bus_page, "radio": plan_page.radio_page}


def build_node(node, tmp_path):
    exe = tmp_path / f"{node}.exe"
    if not exe.exists():
        subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Werror", "-fsanitize=undefined",
                        "-fno-sanitize-recover", "-I", ROOT / "tests/host/include",
                        "-I", ROOT / "trusted/node/include", "-DCS_PAGE_ADDR=((const void *)host_page)",
                        ROOT / f"trusted/node/{node}/src/main.c", ROOT / "tests/host/fake_zephyr.c",
                        "-o", exe], check=True)
    return exe


def run_node(node, plan, frames, tmp_path):
    """The node's log lines; ``frames``: (ms, id, 8 or fewer data bytes[, flags]) in any order."""
    return run_page(node, PAGES[node](plan), frames, tmp_path)


def run_page(node, page, frames, tmp_path):
    exe = build_node(node, tmp_path)
    path = tmp_path / f"plan_{node}.bin"
    path.write_bytes(page)
    text = "".join(f"{f[0]} {f[1]:x} {f[3] if len(f) > 3 else 0} {bytes(f[2]).hex()}\n"
                   for f in sorted(frames, key=lambda f: f[0]))
    return subprocess.run([exe], input=text, capture_output=True, text=True, check=True, timeout=60,
                          env={**os.environ, "CS_PAGE": str(path)}).stdout.splitlines()


def switch(ms, bits):
    return ms, 0x200, bytes([bits, 0, 0, 0, 0, 0, 0, 0])
