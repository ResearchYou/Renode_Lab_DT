from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KIT_DIR = Path(__file__).resolve().parents[1]

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))

# The sandbox changes user, so its tests need root. On a workstation a test marked `root` runs
# again in a user and pid namespace of its own, where this user is root; as root in a container
# it runs directly.
IN_NAMESPACE = "LABKIT_TEST_IN_NAMESPACE"
UNSHARE = ["unshare", "--map-auto", "--map-root-user", "--pid", "--fork", "--mount-proc", "--kill-child"]


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "root: needs root in a container or a user namespace")


@pytest.fixture(autouse=True)
def _no_lab_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """In a lab pod these name the pod's own run, and results would carry it."""
    monkeypatch.delenv("LAB_RUN_ID", raising=False)
    monkeypatch.delenv("LAB_PREVIOUS_RESULTS", raising=False)


def _namespace_works() -> bool:
    if shutil.which("unshare") is None:
        return False
    return subprocess.run([*UNSHARE, "true"], stdin=subprocess.DEVNULL, capture_output=True).returncode == 0


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    if pyfuncitem.get_closest_marker("root") is None or os.geteuid() == 0:
        return None
    if not _namespace_works():
        pytest.skip("needs root, or a user namespace with a range of mapped ids (/etc/subuid)")
    node = f"{pyfuncitem.path}::{pyfuncitem.nodeid.split('::', 1)[1]}"
    done = subprocess.run(
        [*UNSHARE, sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", node],
        cwd=KIT_DIR, env={**os.environ, IN_NAMESPACE: "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode == 0 and " skipped" in done.stdout:
        pytest.skip("skipped in the namespace: " + done.stdout.strip().splitlines()[-1])
    if done.returncode != 0 or " passed" not in done.stdout:
        pytest.fail(done.stdout[-6000:] + done.stderr[-2000:], pytrace=False)
    return True
