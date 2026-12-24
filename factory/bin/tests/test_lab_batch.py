"""`lab batch` end to end against a fake cluster: ssh, scp and rsync are stubs, the rest is real."""

from __future__ import annotations

import os
import re
import stat
import subprocess
import time
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1] / "lab"

# ssh HOST /srv/lab/bin/lab-remote --args-b64 X: "runs the pod" by unpacking the upload in a
# directory of its own and running --cmd there with the container's paths moved into it.
SSH = r"""#!/usr/bin/env python3
import base64, json, os, pathlib, subprocess, sys, tarfile, time
root = pathlib.Path(os.environ["FAKE_CLUSTER"])
argv = json.loads(base64.b64decode(sys.argv[sys.argv.index("--args-b64") + 1]))
opt = {argv[i]: argv[i + 1] for i in range(1, len(argv) - 1) if argv[i].startswith("--")}
run_id = opt["--run-id"]
if argv[0] == "cancel":
    (root / f"cancelled-{run_id}").write_text("")
    sys.exit(0)
if os.environ.get("FAKE_HANG"):
    (root / "started").write_text("")
    while not (root / f"cancelled-{run_id}").exists():  # `cancel` stops the waiting lab-remote
        time.sleep(0.05)
    sys.exit(143)
run = root / "runs" / run_id
run.mkdir(parents=True)
(run / "argv.json").write_text(json.dumps(argv))
if run_id == os.environ.get("FAKE_DEAD_POD"):
    sys.exit(1)
pod = root / "pods" / run_id
(pod / "pack").mkdir(parents=True)
(run / "output").mkdir()
with tarfile.open(root / f"{run_id}.tgz") as tar:
    tar.extractall(pod / "pack", filter="fully_trusted")
cmd = opt["--cmd"].replace(opt["--firmware-path"], str(pod / "pack"))
cmd += f" --firmware {pod}/firmware --output {run}/output --scratch {pod}/scratch"
env = dict(os.environ, FW=f"{pod}/firmware", OUT=f"{run}/output")
with open(run / "log.txt", "w") as log:
    sys.exit(subprocess.run(["bash", "-c", cmd], stdout=log, stderr=log, env=env).returncode)
"""
SCP = '#!/bin/bash\ncp "${@: -2:1}" "$FAKE_CLUSTER/$(basename "${@: -1}")"\n'
RSYNC = '#!/bin/bash\nsrc="${@: -2:1}"; cp -r "$FAKE_CLUSTER/runs/$(basename "$src")/." "${@: -1}"\n'
ENTRY = ('ok=$(cat "$FW/ok"); echo "{\\"passed\\": $ok, \\"checks\\": [{\\"id\\": \\"c\\", \\"passed\\": $ok}]}"'
         ' > "$OUT/results.json"; [ "$ok" = true ]')


@pytest.fixture
def cluster(tmp_path: Path):
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, text in (("ssh", SSH), ("scp", SCP), ("rsync", RSYNC), ("sleep", "#!/bin/sh\n")):
        (stubs / name).write_text(text)
        (stubs / name).chmod(0o755)
    (tmp_path / "cluster").mkdir()
    pack = tmp_path / "pack"
    for tree, ok in (("base", "true"), ("overlay/bad", "false")):
        (pack / tree).mkdir(parents=True)
        (pack / tree / "ok").write_text(ok)
    (pack / "base" / "CMakeLists.txt").write_text("")
    (pack / "base" / ".git-credentials").write_text("never uploaded")
    (tmp_path / "rows.tsv").write_text(
        "ref\tbase\nbad\tbase=base overlay=overlay/bad\nref2\tbase\tA=1\n")

    def lab(*extra: str, start=subprocess.run, **env: str):
        kwargs = {"timeout": 60} if start is subprocess.run else {}
        return start(
            ["bash", str(LAB), "batch", "--image", "renode-lab/x:1", "--rows", "rows.tsv", "--pack", "pack",
             "--id", "t1", "--out", "out", "--cmd", ENTRY, *extra],
            cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs,
            env=dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", FAKE_CLUSTER=str(tmp_path / "cluster"),
                     HOME=str(tmp_path), **env))
    return lab


def verdicts(root: Path) -> list[list[str]]:
    return [line.split("\t")[:4] for line in (root / "out/table.tsv").read_text().splitlines()[1:]]


WANT = [["ref", "0", "pass", "-"], ["bad", "1", "fail", "c"], ["ref2", "0", "pass", "-"]]


def test_batch_runs_all_rows_in_one_pod(cluster, tmp_path: Path) -> None:
    done = cluster("--env", "B=2")
    assert done.returncode == 0, done.stderr
    assert verdicts(tmp_path) == WANT
    assert (tmp_path / "out/output/batch/bad/results.json").is_file()
    assert [p.name for p in (tmp_path / "cluster/runs").iterdir()] == ["t1"]
    argv = (tmp_path / "cluster/runs/t1/argv.json").read_text()
    for want in ('"--cpu", "2"', '"--mem", "3Gi"', '"--timeout", "3300"', '"--env", "B=2"',
                 '"--collect", "/workspace/output/batch"'):
        assert want in argv
    assert not list((tmp_path / "cluster/pods").rglob(".git-credentials"))


def test_parallel_deals_the_rows_to_pods_and_merges_one_table(cluster, tmp_path: Path) -> None:
    done = cluster("--parallel", "2")
    assert done.returncode == 0, done.stderr
    assert verdicts(tmp_path) == WANT
    assert sorted(p.name for p in (tmp_path / "cluster/runs").iterdir()) == ["t1-p1", "t1-p2"]


def test_rows_of_a_pod_that_died_are_not_run_and_fail_the_batch(cluster, tmp_path: Path) -> None:
    done = cluster("--parallel", "2", FAKE_DEAD_POD="t1-p2")
    assert done.returncode != 0
    assert verdicts(tmp_path) == [WANT[0], ["bad", "-", "not-run", "-"], WANT[2]]


def test_a_stopped_batch_cancels_its_pods(cluster, tmp_path: Path) -> None:
    batch = cluster(start=subprocess.Popen, FAKE_HANG="1")
    deadline = time.monotonic() + 30
    while not (tmp_path / "cluster/started").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    batch.terminate()
    batch.communicate(timeout=30)
    assert batch.returncode == 143
    assert (tmp_path / "cluster/cancelled-t1").exists()


def test_mistakes_are_refused_before_the_upload(cluster, tmp_path: Path) -> None:
    (tmp_path / "rows.tsv").write_text("a\tnowhere\n")
    done = cluster()
    assert done.returncode == 2 and "no directory 'nowhere'" in done.stderr
    (tmp_path / "rows.tsv").write_text("a\tbase\n")
    (tmp_path / "pack/base/big").write_bytes(os.urandom(800_000))
    done = cluster()
    assert done.returncode != 0 and "the limit is 700000" in done.stderr
    assert not (tmp_path / "cluster/runs").exists()


def test_an_output_directory_with_old_results_is_refused(cluster, tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out/table.tsv").write_text("old")
    done = cluster()
    assert done.returncode == 2 and "is not empty" in done.stderr


def test_help_describes_batch_and_the_rows_format() -> None:
    done = subprocess.run(["bash", str(LAB), "batch", "--help"], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0
    assert "lab batch --image" in done.stdout and "base=DIR overlay=DIR" in done.stdout
    assert "set -euo" not in done.stdout


def test_client_and_runner_agree_on_the_upload_limit_and_the_mount() -> None:
    limit = re.search(r"^UPLOAD_LIMIT=(\d+)$", LAB.read_text(), re.M).group(1)
    remote = (LAB.parents[1] / "remote/lab-remote").read_text()
    assert f"> {int(limit):_}" in remote
    assert LAB.stat().st_mode & stat.S_IXUSR
