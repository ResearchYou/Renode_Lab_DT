"""`lab run --previous` uploads the earlier results beside the firmware and names them to lab-remote."""

from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1] / "lab"


def lab(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, text in (("ssh", 'echo "${@: -1}" > "$SEEN/args"'), ("scp", 'cp "${@: -2:1}" "$SEEN/$(basename "${@: -1}")"'),
                       ("rsync", "true")):
        (stubs / name).write_text(f"#!/bin/bash\n{text}\n")
        (stubs / name).chmod(0o755)
    return subprocess.run(["bash", str(LAB), "run", "--image", "x:1", "--id", "t1", "--out", str(tmp_path / "out"), *extra],
                          capture_output=True, text=True, timeout=30,
                          env=dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", SEEN=str(tmp_path), HOME=str(tmp_path)))


def test_previous_results_are_uploaded(tmp_path: Path) -> None:
    (tmp_path / "old.json").write_text('{"checks": []}')
    done = lab(tmp_path, "--previous", str(tmp_path / "old.json"))
    assert done.returncode == 0, done.stderr
    argv = json.loads(base64.b64decode((tmp_path / "args").read_text().split()[-1]))
    assert argv[argv.index("--previous") + 1] == "/srv/lab/runs/_uploads/t1.previous.json"
    assert (tmp_path / "t1.previous.json").read_text() == '{"checks": []}'


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    refused = lab(tmp_path, "--previous", str(tmp_path / "none.json"))
    assert refused.returncode == 2 and "previous results not found" in refused.stderr
