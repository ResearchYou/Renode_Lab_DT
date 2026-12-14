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


def quota(used_cpu: str, used_mem: str) -> dict:
    return {"status": {"hard": {"requests.cpu": "16", "requests.memory": "22Gi",
                                "limits.cpu": "20", "limits.memory": "26Gi"},
                       "used": {"requests.cpu": used_cpu, "requests.memory": used_mem,
                                "limits.cpu": used_cpu, "limits.memory": used_mem}}}


def test_quantity_reads_cores_and_bytes() -> None:
    module = load()
    assert module.quantity("500m") == 0.5
    assert module.quantity("4") == 4
    assert module.quantity("20992Mi") == 20992 * 2**20
    assert module.quantity("6Gi") == 6 * 2**30


def test_a_run_waits_while_the_quota_is_full_and_fits_when_room_frees() -> None:
    module = load()
    short = module.quota_shortfall([quota("13", "20992Mi")], "4", "4Gi")
    assert short is not None and "requests.cpu" in short
    assert module.quota_shortfall([quota("12", "18Gi")], "4", "4Gi") is None
    assert module.quota_shortfall([], "4", "4Gi") is None


def test_a_run_larger_than_the_whole_quota_is_refused() -> None:
    module = load()
    assert module.quota_never_fits([quota("0", "0")], "4", "4Gi") is None
    assert "requests.memory" in module.quota_never_fits([quota("0", "0")], "2", "30Gi")


def test_cancel_only_signals_a_lab_remote_process() -> None:
    import os
    module = load()
    # the test runner is python running pytest, not lab-remote: never a cancel target
    assert module.is_lab_remote(os.getpid()) is False
    assert module.is_lab_remote(2**22 + 12345) is False


def test_gc_leaves_young_jobs_and_configmaps_of_live_runs_alone() -> None:
    from datetime import datetime, timezone
    module = load()
    now = datetime(2026, 12, 14, 5, 0, 0, tzinfo=timezone.utc).timestamp()
    jobs = [
        {"metadata": {"name": "lab-run-old"}, "status": {"succeeded": 1, "completionTime": "2026-12-14T04:30:00Z"}},
        {"metadata": {"name": "lab-run-just-done"}, "status": {"succeeded": 1, "completionTime": "2026-12-14T04:59:00Z"}},
        {"metadata": {"name": "lab-run-running"}, "status": {"active": 1}},
    ]
    cms = [
        {"metadata": {"name": "lab-run-running", "creationTimestamp": "2026-12-14T04:00:00Z"}},
        {"metadata": {"name": "lab-run-orphan", "creationTimestamp": "2026-12-14T04:10:00Z"}},
        {"metadata": {"name": "lab-run-starting", "creationTimestamp": "2026-12-14T04:59:50Z"}},
    ]
    old_jobs, old_cms = module.gc_targets(jobs, cms, now)
    assert old_jobs == ["lab-run-old"]
    assert old_cms == ["lab-run-orphan"]


def test_kubectl_failure_reports_stderr_instead_of_a_traceback(monkeypatch) -> None:
    import subprocess
    import pytest
    module = load()

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "metadata.annotations: Too long\n")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    with pytest.raises(SystemExit) as raised:
        module.kubectl("create", "-f", "-", input_text="{}")
    assert "kubectl create -f failed: metadata.annotations: Too long" in str(raised.value)
    assert module.kubectl("get", "pods", check=False).returncode == 1


def test_run_objects_are_created_not_applied() -> None:
    text = LAB_REMOTE.read_text()
    assert 'kubectl("apply"' not in text


def test_kubectl_output_with_invalid_utf8_is_kept(monkeypatch, tmp_path) -> None:
    """A pod log with raw UART bytes must not crash lab-remote (it used to lose the log)."""
    module = load()
    fake = tmp_path / "kubectl"
    fake.write_bytes(b"#!/bin/sh\nprintf 'boot \\317\\377 ok\\n'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    out = module.kubectl("logs", "pod", check=False).stdout
    assert out.startswith("boot ") and out.endswith(" ok\n")
