"""Unit tests for the pure helpers of lab-remote (the file has no .py suffix)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path

LAB_REMOTE = Path(__file__).resolve().parents[1] / "lab-remote"


def load():
    loader = importlib.machinery.SourceFileLoader("lab_remote", str(LAB_REMOTE))
    spec = importlib.util.spec_from_loader("lab_remote", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_oom_killed_names_the_memory_limit() -> None:
    status, message = load().killed_status({"reason": "OOMKilled", "exitCode": 137}, "4Gi")
    assert status == "error:OOMKilled"
    assert "--mem 4Gi" in message


def test_sigkill_without_oom_reason_is_reported() -> None:
    status, message = load().killed_status({"reason": "Error", "exitCode": 137}, "1Gi")
    assert status == "error:killed"
    assert "exit 137" in message


def test_ordinary_failure_is_not_a_kill() -> None:
    assert load().killed_status({"reason": "Error", "exitCode": 1}, "1Gi") is None
    assert load().killed_status({}, "1Gi") is None
