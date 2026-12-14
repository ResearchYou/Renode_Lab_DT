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


def manifest_args(**extra):
    import argparse
    base = dict(env=[], cmd="true", run_id="r1", firmware_path="/workspace/firmware", cpu="1", mem="1Gi",
                node="", timeout=60, owner="")
    base.update(extra)
    return argparse.Namespace(**base)


def test_owner_label_is_a_valid_label_value() -> None:
    module = load()
    assert module.owner_label("renode-gt-08-r4-feedback") == "renode-gt-08-r4-feedback"
    assert module.owner_label("a b/c") == "a-b-c"
    assert len(module.owner_label("x" * 100)) == 63
    assert module.owner_label("") == ""


def test_job_carries_the_owner_label_only_when_set() -> None:
    module = load()
    labelled = module.job_manifest(manifest_args(owner="renode-yk-02"), "img", False)
    assert labelled["metadata"]["labels"]["lab-owner"] == "renode-yk-02"
    plain = module.job_manifest(manifest_args(), "img", False)
    assert "lab-owner" not in plain["metadata"]["labels"]
