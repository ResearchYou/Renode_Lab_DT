"""Uploads from the lab client never carry credential files (firmware tarballs, build contexts)."""

from __future__ import annotations

import re
import subprocess
import tarfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[1] / "lab"


def pack_script() -> str:
    text = LAB.read_text()
    excludes = re.search(r"^SECRET_EXCLUDES=\(.*\)$", text, re.M)
    pack = re.search(r"^pack_firmware\(\) \{.*?^\}$", text, re.S | re.M)
    assert excludes and pack, "SECRET_EXCLUDES or pack_firmware missing in factory/bin/lab"
    return f"set -euo pipefail\n{excludes.group(0)}\n{pack.group(0)}\n"


def test_firmware_tarball_leaves_out_credentials_and_old_runs(tmp_path: Path) -> None:
    src = tmp_path / "repo"
    for rel in ["src/main.c", ".git-credentials", ".netrc", "sub/.git-credentials",
                "lab-runs/r1/log.txt", "output/results.json", "build/zephyr.elf", ".git/config"]:
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text("x")
    tgz = tmp_path / "fw.tgz"
    subprocess.run(["bash", "-c", pack_script() + 'pack_firmware "$1" "$2"', "_", str(src), str(tgz)],
                   check=True, timeout=30)
    with tarfile.open(tgz) as tar:
        names = {n.removeprefix("./") for n in tar.getnames()}
    assert "src/main.c" in names
    for gone in [".git-credentials", ".netrc", "sub/.git-credentials", "lab-runs/r1/log.txt",
                 "output/results.json", "build/zephyr.elf", ".git/config"]:
        assert gone not in names


def test_build_context_sync_excludes_credentials() -> None:
    rsync = re.search(r"retry255 rsync .*?/srv/lab/contexts/", LAB.read_text(), re.S)
    assert rsync, "build-context rsync not found"
    assert '"${SECRET_EXCLUDES[@]}"' in rsync.group(0)
