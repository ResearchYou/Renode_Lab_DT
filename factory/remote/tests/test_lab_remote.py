"""Unit tests for the pure helpers of lab-remote (the file has no .py suffix)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import subprocess
import sys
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


def test_a_run_that_never_gets_room_is_refused_and_not_started(monkeypatch) -> None:
    import json
    import types

    module = load()
    full = json.dumps({"items": [quota("16", "8Gi")]})
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=full))
    clock = iter(range(0, 100000, 50))
    monkeypatch.setattr(module.time, "time", lambda: next(clock))
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    waited, error = module.wait_for_quota("2", "6Gi", 100)
    assert waited > 100
    assert "never started" in error and "requests.cpu" in error


def test_a_run_gets_room_after_waiting(monkeypatch) -> None:
    import json
    import types

    module = load()
    answers = iter([json.dumps({"items": [quota("16", "8Gi")]}), json.dumps({"items": [quota("12", "8Gi")]})])
    monkeypatch.setattr(module, "lab_pods", lambda: [])
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=next(answers)))
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    waited, error = module.wait_for_quota("2", "6Gi", 100)
    assert error is None


def test_a_worker_run_waits_while_a_persona_run_is_waiting(monkeypatch, tmp_path) -> None:
    import json
    import types

    module = load()
    monkeypatch.setattr(module, "PRIORITY_DIR", tmp_path / "quota-wait")
    monkeypatch.setattr(module.time, "sleep", lambda s: None)
    room = json.dumps({"items": [quota("2", "2Gi")]})
    full = json.dumps({"items": [quota("16", "22Gi")]})

    # A persona run that finds the namespace full leaves a marker while it waits.
    answers = iter([full, full, room])
    monkeypatch.setattr(module, "lab_pods", lambda: [])
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=next(answers)))
    seen = []
    monkeypatch.setattr(module, "mark_waiting", lambda run_id, waiting, real=module.mark_waiting:
                        (seen.append(waiting), real(run_id, waiting))[1])
    waited, error = module.wait_for_quota("2", "4Gi", 100, "p-12345678-r01")
    assert error is None and seen == [True, True, False]
    assert module.priority_waiting() == []

    # While such a marker is fresh, a worker's run does not take the room that would fit it.
    module.mark_waiting("p-12345678-r02", True)
    clock = iter(range(0, 100000, 50))
    monkeypatch.setattr(module.time, "time", lambda: next(clock))
    monkeypatch.setattr(module, "priority_waiting", lambda own=None: ["p-12345678-r02"])
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=room))
    waited, error = module.wait_for_quota("2", "2Gi", 100, "vg04-ref")
    assert "p-12345678-r02" in error and "goes first" in error


def test_room_is_handed_out_to_one_run_at_a_time(monkeypatch, tmp_path) -> None:
    import fcntl
    import json
    import types

    module = load()
    monkeypatch.setattr(module, "QUOTA_LOCK", tmp_path / "quota.lock")
    monkeypatch.setattr(module, "PRIORITY_DIR", tmp_path / "quota-wait")
    monkeypatch.setattr(module.time, "sleep", lambda s: None)

    def free() -> bool:
        with open(tmp_path / "quota.lock", "a") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fcntl.flock(other, fcntl.LOCK_UN)
            return True

    room = json.dumps({"items": [quota("2", "2Gi")]})
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=room))
    waited, error = module.wait_for_quota("2", "2Gi", 100, "vg04-ref")
    assert error is None and not free()   # held until the caller has seen the pod
    module.quota_unlock()
    assert free()

    full = json.dumps({"items": [quota("16", "22Gi")]})
    clock = iter(range(0, 100000, 50))
    monkeypatch.setattr(module.time, "time", lambda: next(clock))
    monkeypatch.setattr(module, "kubectl", lambda *a, **k: types.SimpleNamespace(stdout=full))
    waited, error = module.wait_for_quota("2", "2Gi", 100, "vg04-ref")
    assert "never started" in error and free()   # a run that is refused holds nothing


def test_a_stale_persona_marker_holds_nobody(monkeypatch, tmp_path) -> None:
    import os

    module = load()
    monkeypatch.setattr(module, "PRIORITY_DIR", tmp_path)
    old = tmp_path / "p-dead-r01"
    old.touch()
    os.utime(old, (1, 1))
    (tmp_path / "p-live-r01").touch()
    assert module.priority_waiting() == ["p-live-r01"]
    assert module.priority_waiting(own="p-live-r01") == []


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


def fake_kubectl_returning(module, monkeypatch, stdout: str) -> list:
    import subprocess
    calls: list = []

    def fake(*args, input_text=None, check=True):
        calls.append(args)
        return subprocess.CompletedProcess(list(args), 0, stdout, "")

    monkeypatch.setattr(module, "kubectl", fake)
    return calls


def test_pod_for_takes_only_the_new_jobs_pod_and_skips_terminating_ones(monkeypatch) -> None:
    """gt8s-suite: an old pod of the same run id made a rerun finish in 0.18 s with no log."""
    import json
    module = load()
    old = {"metadata": {"name": "old", "deletionTimestamp": "2026-12-14T07:11:00Z"}, "status": {"phase": "Failed"}}
    new = {"metadata": {"name": "new"}, "status": {"phase": "Pending"}}
    calls = fake_kubectl_returning(module, monkeypatch, json.dumps({"items": [old, new]}))
    assert module.pod_for("gt8s-suite", "uid-123")["metadata"]["name"] == "new"
    assert "batch.kubernetes.io/controller-uid=uid-123" in calls[-1]
    calls = fake_kubectl_returning(module, monkeypatch, json.dumps({"items": [old]}))
    assert module.pod_for("gt8s-suite", "uid-123") is None
    module.pod_for("gt8s-suite")
    assert "lab-run-id=gt8s-suite" in calls[-1]


def test_job_uid_is_read_from_create_output() -> None:
    module = load()
    assert module.job_uid_of('{"metadata": {"name": "lab-run-x", "uid": "abc-1"}}') == "abc-1"
    assert module.job_uid_of("job.batch/lab-run-x created") == ""
    assert module.job_uid_of("{}") == ""


def test_job_create_error_is_limited_to_the_new_job(monkeypatch) -> None:
    import json
    module = load()
    calls = fake_kubectl_returning(module, monkeypatch, json.dumps({"items": [{"message": "exceeded quota"}]}))
    assert module.job_create_error("r1", "uid-9") == "exceeded quota"
    assert any("involvedObject.uid=uid-9" in a for a in calls[-1])


def test_a_rerun_stops_the_earlier_lab_remote_of_the_same_id(monkeypatch, tmp_path) -> None:
    module = load()
    pid_file = tmp_path / "remote.pid"
    signals: list = []
    alive = {4242: True}
    monkeypatch.setattr(module, "is_lab_remote", lambda pid: alive.get(pid, False))

    def fake_kill(pid, sig):
        signals.append((pid, sig))
        alive[pid] = False

    monkeypatch.setattr(module.os, "kill", fake_kill)
    assert module.stop_previous(pid_file) is False          # no pid file
    pid_file.write_text("4242")
    assert module.stop_previous(pid_file, wait_s=1) is True
    assert signals == [(4242, module.signal.SIGTERM)]
    pid_file.write_text("5151")                             # not a lab-remote process
    assert module.stop_previous(pid_file) is False
    assert len(signals) == 1


def test_an_evicted_pod_is_a_platform_error_not_a_result() -> None:
    """Round 6: DiskPressure evicted a check pod; it came back as an empty failure in 0.18 s."""
    module = load()
    evicted = {"spec": {"nodeName": "k8s-worker1"},
               "status": {"phase": "Failed", "reason": "Evicted", "message": "The node had condition: [DiskPressure]. "}}
    assert module.rejected_status(evicted) == (
        "error:Evicted", "The node had condition: [DiskPressure]. (node k8s-worker1)")
    refused = {"status": {"phase": "Failed", "reason": "OutOfcpu"}}
    assert module.rejected_status(refused) == ("error:OutOfcpu", "the kubelet failed the pod (OutOfcpu) (node unknown)")
    assert module.rejected_status({"status": {"phase": "Failed"}}) is None
    assert module.rejected_status({"status": {"phase": "Failed", "reason": "DeadlineExceeded"}}) is None
    assert module.rejected_status({"status": {"phase": "Running", "reason": "Evicted"}}) is None


def test_job_passes_the_run_id_to_the_container_environment() -> None:
    module = load()
    manifest = module.job_manifest(manifest_args(run_id="kit-run-7"), "img", False)
    env = {item["name"]: item["value"] for item in manifest["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["LAB_RUN_ID"] == "kit-run-7"
    assert env["LAB_CMD"] == "true"


def spill_pod(mem: str, node: str | None, phase: str = "Running", label: bool = True) -> dict:
    return {"metadata": {"labels": {"lab-spill": "1"} if label else {}},
            "spec": {"nodeName": node, "containers": [{"resources": {"requests": {"cpu": "2", "memory": mem}}}]},
            "status": {"phase": phase}}


def test_a_run_may_use_the_control_plane_node_only_within_the_cap(monkeypatch) -> None:
    module = load()
    assert not module.spill_allowed([], "2", "3Gi")  # off unless a node is named
    monkeypatch.setattr(module, "SPILL_NODE", "k8s-master")
    assert module.spill_allowed([], "2", "3Gi")
    # One run of 3 GiB is there: a second fits (6 GiB, 4 CPU), a third does not.
    assert module.spill_allowed([spill_pod("3Gi", "k8s-master")], "2", "3Gi")
    two = [spill_pod("3Gi", "k8s-master"), spill_pod("3Gi", None, "Pending")]
    assert not module.spill_allowed(two, "2", "1Gi")
    # Runs that took the toleration but were placed on a worker, or have ended, hold nothing.
    elsewhere = [spill_pod("3Gi", "k8s-worker1"), spill_pod("3Gi", "k8s-master", "Succeeded"),
                 spill_pod("4Gi", "k8s-master", label=False)]
    assert module.spill_allowed(elsewhere, "2", "4Gi")
    # 4 GiB there and 3 GiB wanted is over the cap; a run pinned to a worker never asks.
    assert not module.spill_allowed([spill_pod("4Gi", "k8s-master")], "2", "3Gi")
    assert not module.spill_allowed([], "2", "3Gi", node="k8s-worker1")
    assert not module.spill_allowed([], "2", "8Gi")


def test_only_a_run_allowed_there_tolerates_the_control_plane_taint() -> None:
    module = load()
    plain = module.job_manifest(manifest_args(), "img", False)["spec"]["template"]
    assert "tolerations" not in plain["spec"] and "lab-spill" not in plain["metadata"]["labels"]
    spill = module.job_manifest(manifest_args(spill=True), "img", False)["spec"]["template"]
    assert spill["spec"]["tolerations"][0]["key"] == "node-role.kubernetes.io/control-plane"
    assert spill["metadata"]["labels"]["lab-spill"] == "1"
    prefer = spill["spec"]["affinity"]["nodeAffinity"]["preferredDuringSchedulingIgnoredDuringExecution"][0]
    assert prefer["preference"]["matchExpressions"][0]["operator"] == "DoesNotExist"


def test_a_run_that_fits_nowhere_waits_although_the_quota_has_room(monkeypatch) -> None:
    module = load()
    monkeypatch.setattr(module, "SPILL_NODE", "k8s-master")

    def worker_pod(mem: str) -> dict:
        return spill_pod(mem, "k8s-worker1", label=False)

    # Workers hold 20 of 22 GiB, the control-plane node holds its 6 GiB: 3 GiB fits nowhere.
    pods = [worker_pod("4Gi")] * 5 + [spill_pod("3Gi", "k8s-master"), spill_pod("3Gi", "k8s-master")]
    assert "workers' share" in module.placement_shortfall(pods, "2", "3Gi")
    # 2 GiB still fits the workers; and with one run gone from the control-plane node, 3 GiB fits there.
    assert module.placement_shortfall(pods, "2", "2Gi") is None
    assert module.placement_shortfall(pods[:-1], "2", "3Gi") is None
    # A run pinned to a worker never counts on the control-plane node.
    assert "workers' share" in module.placement_shortfall(pods[:-1], "2", "3Gi", node="k8s-worker1")


def test_previous_results_are_named_in_the_environment_only_when_given() -> None:
    module = load()

    def env(**extra) -> dict:
        pod = module.job_manifest(manifest_args(**extra), "img", False)["spec"]["template"]["spec"]
        return {item["name"]: item["value"] for item in pod["containers"][0]["env"]}
    assert env(previous="/srv/lab/runs/_uploads/r1.previous.json")["LAB_PREVIOUS_RESULTS"] == "/lab/previous-results.json"
    assert "LAB_PREVIOUS_RESULTS" not in env(previous="")


def test_previous_results_travel_in_the_configmap_or_are_left_out(monkeypatch, tmp_path) -> None:
    import json
    import types

    module = load()
    monkeypatch.setattr(module, "RUNS", tmp_path)
    monkeypatch.setattr(module, "wait_for_quota", lambda *a, **k: (0.0, None))
    monkeypatch.setattr(module, "lab_pods", lambda: [])
    created = []

    class Stop(Exception):
        pass

    def kubectl(*args, input_text="", **kwargs):
        if args[0] == "create":
            created.append(json.loads(input_text))
            if created[-1]["kind"] == "Job":
                raise Stop
        return types.SimpleNamespace(stdout="", returncode=0)
    monkeypatch.setattr(module, "kubectl", kubectl)
    previous = tmp_path / "previous.json"
    for text, sent in (('{"checks": []}', True), ("x" * module.CONFIGMAP_LIMIT, False)):
        previous.write_text(text)
        created.clear()
        args = manifest_args(image="img", firmware_tar="", previous=str(previous), collect=[])
        try:
            module.run_job(args)
        except Stop:
            pass
        config, job = created
        assert (config["data"].get(module.PREVIOUS_NAME) == text) is sent
        assert ("LAB_PREVIOUS_RESULTS" in json.dumps(job)) is sent


def test_runs_stay_off_nodes_listed_as_unfit(tmp_path, monkeypatch):
    """25 Dec: k8s-worker1 was short of disk and evicted every run that landed on it."""
    remote = load()
    listed = tmp_path / "avoid-nodes"
    listed.write_text("# disk pressure\nk8s-worker1  # 02:10\n\n", encoding="utf-8")
    monkeypatch.setattr(remote, "AVOID_FILE", listed)
    assert remote.avoided_nodes() == ["k8s-worker1"]
    args = manifest_args()
    pod = remote.job_manifest(args, "img", False)["spec"]["template"]["spec"]
    terms = pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms[0]["matchExpressions"][0] == {"key": "kubernetes.io/hostname", "operator": "NotIn",
                                               "values": ["k8s-worker1"]}
    args.node = "k8s-worker1"  # an explicit pin is the operator's own decision
    assert "affinity" not in remote.job_manifest(args, "img", False)["spec"]["template"]["spec"]
    monkeypatch.setattr(remote, "AVOID_FILE", tmp_path / "none")
    assert remote.avoided_nodes() == []


def test_new_work_waits_while_the_cluster_is_held(tmp_path, monkeypatch):
    """25 Dec: moving a node's container storage takes the API server away for a few minutes."""
    remote = load()
    hold = tmp_path / "hold"
    monkeypatch.setattr(remote, "HOLD_FILE", hold)
    naps: list[float] = []
    monkeypatch.setattr(remote.time, "sleep", lambda s: naps.append(s))
    remote.wait_while_held()
    assert naps == []  # no hold file, no wait
    hold.write_text("storage move\n", encoding="utf-8")

    def nap(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) == 3:
            hold.unlink()

    monkeypatch.setattr(remote.time, "sleep", nap)
    remote.wait_while_held(poll_s=5)
    assert naps == [5, 5, 5]
    hold.write_text("forgotten\n", encoding="utf-8")
    naps.clear()
    remote.wait_while_held(limit_s=0)  # a forgotten hold does not block for ever
    assert naps == []


def test_a_build_says_what_it_was_made_from(tmp_path, monkeypatch, capsys) -> None:
    remote = load()
    (tmp_path / "contexts/x/docker").mkdir(parents=True)
    (tmp_path / "contexts/x/docker/Dockerfile").write_text("FROM scratch\n")
    monkeypatch.setattr(remote, "CONTEXTS", tmp_path / "contexts")
    monkeypatch.setattr(remote, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(remote, "HOLD_FILE", tmp_path / "none")
    monkeypatch.setattr(remote.subprocess, "run", lambda cmd, **kwargs: subprocess.CompletedProcess(
        cmd, 0, stdout='{"containerimage.digest": "sha256:1"}'))

    def line(*extra: str) -> dict:
        monkeypatch.setattr(sys, "argv", ["lab-remote", "build", "--context", "x", "--image", "renode-lab/x:t1", *extra])
        assert remote.main() == 0
        return json.loads(capsys.readouterr().out.splitlines()[-1])

    told = line("--revision", "6226191", "--dirty", "false", "--build-arg", "LEVEL=2")
    assert (told["revision"], told["dirty"], told["build_args"]) == ("6226191", False, {"LEVEL": "2"})
    assert told["digest"] == "sha256:1"
    assert line("--revision", "6226191", "--dirty", "unknown")["dirty"] is None
    old = line()  # a client that does not know the options
    assert (old["revision"], old["dirty"], old["build_args"]) == ("", None, {})
