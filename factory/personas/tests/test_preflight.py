from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import preflight

ROOT = Path(__file__).resolve().parents[3]
IMAGE = "renode-lab/boiler:bg07"
BUILD, OLD_BUILD = "sha256:" + "a" * 64, "sha256:" + "b" * 64
READY: dict[str, Any] = {
    "name": "boiler", "title": "Boiler", "image": "boiler", "images": {"all": "bg07"}, "persona_images": ["bg07"],
    "rounds": [], "error": None,
    "commit": "c" * 40, "size": [{"level": None, "typed": 100, "starter": "firmware", "reference": "ref", "note": None}],
    "manifest": {"present": True, "levels": [], "checks": ["build", "trip", "trusted-inputs", "run-completes"],
                 "baseline": ["build", "run-completes"]},
    "mutants": {"expected_files": ["EXPECTED"], "patches": 1, "mutants": 1, "unexcused": [], "unparsed": [],
                "patches_without_row": [], "classes": {}, "split_patches": ["split"]},
    "evidence": {"file": "docs/INSTRUCTOR.md", "header": "| Check |", "checks_missing": [], "near": None},
    "void": {"calls": ["check.py:1"], "kit_version": None, "kit_from": None, "base_image": None},
    "run": {"sandbox": ["run.sh:1"], "other_user": [], "builds": [], "mutants_in_image": [], "completion": ["check.py:2"],
            "renode_starts": []},
    "margins": {"file": None, "doc": None, "error": None},
}


class Lab:
    """A registry with one scenario and a directory of lab runs."""

    def __init__(self, root: Path) -> None:
        self.registry, self.runs, self.entry = root / "registry.json", root / "lab-runs", copy.deepcopy(READY)
        self.clock = 0

    def run(self, name: str, code: int, passed: list[str], *, digest: str = BUILD, image: str = IMAGE, **metrics: Any) -> None:
        self.clock += 1
        out = self.runs / name / "output" / "output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(json.dumps(
            {"void": code == 3, "checks": [{"id": i, "passed": i in passed} for i in self.entry["manifest"]["checks"]]}))
        (self.runs / name / "metrics.json").write_text(json.dumps({
            "status": "completed", "image": f"10.0.0.1:5000/{image}", "image_id": f"10.0.0.1:5000/x@{digest}",
            "cmd": "/workspace/scripts/entrypoint.sh", "exit_code": code, "job_created": self.clock, **metrics}))

    def controls(self, digest: str = BUILD) -> None:
        self.run("bg07/bg07-ref-s5", 0, ["build", "trip", "trusted-inputs", "run-completes"], digest=digest)
        self.run("bg07/starter", 1, ["build", "run-completes"], digest=digest)

    def check(self, image: str = IMAGE, pilot: str | None = None) -> dict[str, Any]:
        self.registry.write_text(json.dumps({"scenarios": [self.entry]}))
        return preflight.check(image, registry=self.registry, runs_root=self.runs, pilot=pilot)


@pytest.fixture
def ready(tmp_path: Path) -> Lab:
    lab = Lab(tmp_path)
    lab.controls()
    return lab


def refusal(record: dict[str, Any]) -> str:
    """The one reason of a refused record."""
    assert record["ok"] is False
    [reason] = record["reasons"]
    return reason


def test_a_ready_image_may_start(ready: Lab) -> None:
    record = ready.check()
    assert record["ok"] is True and record["reasons"] == [] and record["pilot"] is None
    assert record["scenario"] == "boiler" and record["image_digest"] == BUILD
    assert record["reference_run"].endswith("bg07-ref-s5") and record["starter_run"].endswith("starter")
    assert record["gate"]["items"]["b"] == "PASS" and record["gate"]["commit"] == "c" * 40


def test_another_tag_than_the_registry_names_is_refused(ready: Lab) -> None:
    ready.run("bg08/ref", 0, [], image="renode-lab/boiler:bg08")
    ready.run("bg08/starter", 1, ["build", "run-completes"], image="renode-lab/boiler:bg08")
    assert "names bg07 for boiler, not bg08" in refusal(ready.check("renode-lab/boiler:bg08"))
    assert "no scenario with the image name 'kettle'" in refusal(ready.check("renode-lab/kettle:bg07"))


def test_a_missing_registry_is_refused(tmp_path: Path) -> None:
    record = preflight.check(IMAGE, registry=tmp_path / "none.json", runs_root=tmp_path)
    assert "holds no registry" in refusal(record)


@pytest.mark.parametrize(("part", "change", "item"), [
    ("evidence", {"file": None}, "(b) evidence table is UNKNOWN"),
    ("mutants", {"expected_files": []}, "(c) mutants is FAIL"),
    ("mutants", {"unexcused": [{"name": "m", "level": None, "verdict": "survives", "class": None}]}, "(c) mutants is FAIL"),
    ("mutants", {"patches_without_row": ["m2"]}, "(c) mutants is UNKNOWN"),
    ("run", {"mutants_in_image": ["Dockerfile:3"]}, "(i) sandbox is FAIL"),
    ("run", {"completion": [], "renode_starts": ["run.sh:9"]}, "(j) end of the run is FAIL"),
])
def test_a_gate_item_the_round_depends_on_refuses(ready: Lab, part: str, change: dict, item: str) -> None:
    ready.entry[part].update(change)
    assert item in refusal(ready.check())


@pytest.mark.parametrize(("part", "change", "item"), [
    ("mutants", {"split_patches": [], "host_suite": ["host-tests"]}, "(d)"),
    ("void", {"calls": []}, "(e)"),
    ("run", {"sandbox": [], "other_user": ["run.sh:2"]}, "(i)"),
    ("run", {"completion": []}, "(j)"),
])
def test_the_other_items_only_warn(ready: Lab, part: str, change: dict, item: str) -> None:
    ready.entry[part].update(change)
    record = ready.check()
    assert record["ok"] is True
    assert any(f"Gate item {item}" in text for text in record["warnings"])


def test_a_level_that_is_too_easy_or_too_large_may_be_tried_again(ready: Lab) -> None:
    ready.entry["size"][0]["typed"] = 900
    ready.entry["rounds"] = [{"tag": "bg07", "level": None, "sessions": 6, "first_run_passes_no_hint": 6,
                              "first_run_passes": 6, "passed_in_budget": 6, "hints_taken": 0}]
    record = ready.check()
    assert record["ok"] is True
    assert (record["gate"]["items"]["a"], record["gate"]["items"]["g"]) == ("FAIL", "FAIL")


def test_no_run_on_disk_is_refused(tmp_path: Path) -> None:
    assert "No graded run" in refusal(Lab(tmp_path).check())


def test_a_missing_reference_or_starter_run_is_refused(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.run("a/ref", 0, [])
    assert "No starter run" in refusal(lab.check())
    other = Lab(tmp_path / "other")
    other.run("a/starter", 1, ["build", "run-completes"])
    assert "No reference run" in refusal(other.check())


def test_mutants_other_commands_and_void_runs_are_no_control_runs(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.run("a/starter", 1, ["build", "run-completes"])
    lab.run("a/mut-ref_stale", 0, [])
    lab.run("a/ref-shell", 0, [], cmd="true")
    lab.run("a/ref-patched", 0, [], cmd="sed -i s/a/b/ check.py; /workspace/scripts/entrypoint.sh")
    lab.run("a/prefix", 0, [])
    lab.run("a/ref-void", 3, [])
    assert "No reference run" in refusal(lab.check())


def test_runs_of_an_older_push_of_the_tag_do_not_count(ready: Lab) -> None:
    """PressGuard ps10: the starter ran on one build of the tag, the personas on the next."""
    ready.run("bg07b/ref", 0, [], digest="sha256:" + "d" * 64)
    record = ready.check()
    assert "No starter run of exactly this build (dddddddddddd)" in refusal(record)
    assert any("pushed more than once" in text for text in record["warnings"])


def test_wrong_verdicts_are_refused(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.run("a/ref", 1, ["build"])
    lab.run("a/starter", 1, ["build", "run-completes"])
    assert "The reference fails on this build" in refusal(lab.check())
    green = Lab(tmp_path / "green")
    green.run("a/ref", 0, [])
    green.run("a/starter", 0, ["build"])
    assert "The untouched starter passes" in refusal(green.check())
    drift = Lab(tmp_path / "drift")
    drift.run("a/ref", 0, [])
    drift.run("a/starter", 1, ["build", "trip"])
    assert refusal(drift.check()).endswith("the difference is in run-completes, trip.")


def test_a_check_the_starter_passes_at_some_phases_only_is_in_no_baseline(ready: Lab) -> None:
    """31 Dec: AquaLine 2 was refused, because its starter waits 36 ms or 88 ms where 50 are asked, by phase."""
    ready.run("bg07/starter-p211", 1, ["build", "run-completes", "trip"])
    assert ready.check()["ok"] is True
    ready.run("bg07/starter-p17", 1, ["build"])
    assert refusal(ready.check()).endswith("the difference is in run-completes.")


def test_a_starter_run_with_a_packs_switch_is_no_baseline(ready: Lab) -> None:
    def switch(name: str) -> None:
        path = ready.runs / name / "output/output/results.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "run": {"matrix_only": "GO_ON=1: goes on after a red suite"}}))
    ready.run("bg07/starter-on", 1, ["build", "trip"])
    assert "does not match the declared baseline" in refusal(ready.check())
    switch("bg07/starter-on")
    assert ready.check()["ok"]
    switch("bg07/starter")
    assert "had a pack's switch set" in refusal(ready.check())


def test_one_failed_reference_run_among_others_warns(ready: Lab) -> None:
    ready.run("bg07/ref-s6", 1, ["build"])
    record = ready.check()
    assert record["ok"] is True and any("1 of 2 reference runs of this build failed" in t for t in record["warnings"])


def test_a_run_with_a_seed_before_the_entrypoint_counts(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.run("a/ref", 0, [], cmd="QN_SEED=1 /workspace/scripts/entrypoint.sh")
    lab.run("a/starter", 1, ["build", "run-completes"], cmd="QN_SEED=1 /workspace/scripts/entrypoint.sh")
    assert lab.check()["ok"] is True


def test_batch_rows_count_as_runs(tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.run("batch-1", 0, [], cmd="python3 runner.py")
    batch = lab.runs / "batch-1" / "output" / "batch"
    for label, passed in (("reference@p0", ["build", "trip"]), ("starter@p0", ["build", "run-completes"])):
        (batch / label).mkdir(parents=True)
        (batch / label / "results.json").write_text(json.dumps({"checks": [{"id": i, "passed": True} for i in passed]}))
    (batch / "table.tsv").write_text("label\texit\tverdict\nreference@p0\t0\tpass\nstarter@p0\t1\tfail\n")
    assert lab.check()["ok"] is True


def test_baseline_is_taken_for_the_level_of_the_tag() -> None:
    entry = {"manifest": {"baseline": {"1": ["build"], "2": ["build", "trip"]}}}
    assert preflight.declared_baseline(entry, "hc12-l2") == {"build", "trip"}
    assert preflight.declared_baseline(entry, "hc12") is None


def test_only_the_level_of_the_tag_counts(ready: Lab) -> None:
    ready.entry["images"] = {"1": "bg07-l1", "2": "bg07"}  # the tag itself does not say level 2
    ready.entry["size"] = [{**ready.entry["size"][0], "level": level} for level in ("1", "2")]
    ready.entry["manifest"]["baseline"] = {"1": ["trip"], "2": ["build", "run-completes"]}
    hole = {"name": "m", "level": "1", "verdict": "survives", "class": None}
    ready.entry["mutants"]["unexcused"] = [hole]
    assert ready.check()["ok"] is True
    hole["level"] = "2"
    assert "(c) mutants is FAIL" in refusal(ready.check())


def test_an_image_of_another_tree_is_refused(ready: Lab) -> None:
    ready.entry["on_disk"] = [{"tag": "bg07", "level": None, "digest": BUILD, "built_from": "d" * 40,
                               "built_from_how": "recorded by lab build", "changed_since": ["harness/check.py"],
                               "starter": {"passed_ids": []}}]
    assert "(k) image = commit is FAIL" in refusal(ready.check())


def test_a_pilot_runs_and_keeps_both_reasons(ready: Lab) -> None:
    ready.entry["evidence"]["file"] = None
    record = ready.check(pilot="first look at\nlevel 2")
    assert record["ok"] is True and record["pilot"] == "first look at level 2"
    assert len(record["reasons"]) == 1
    assert "PILOT, not a result: first look at level 2" in preflight.render(record)
    with pytest.raises(ValueError, match="needs a reason"):
        ready.check(pilot=" ")


def test_command_exits_2_with_one_line_per_reason(ready: Lab) -> None:
    ready.entry["persona_images"] = []
    ready.entry["evidence"]["file"] = None
    ready.check()
    command = [sys.executable, "-m", "factory.personas.preflight", "--image", IMAGE, "--registry", str(ready.registry),
               "--lab-runs", str(ready.runs)]
    refused = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    assert refused.returncode == 2
    assert refused.stdout.count("refused: ") == 2 and "may NOT start" in refused.stdout
    pilot = subprocess.run([*command, "--pilot", "trial"], cwd=ROOT, capture_output=True, text=True)
    assert pilot.returncode == 0 and pilot.stdout.count("overridden: ") == 2
    assert subprocess.run([*command, "--pilot", ""], cwd=ROOT, capture_output=True).returncode == 2


# ---- in a session ------------------------------------------------------------------------


def test_a_refused_session_calls_no_model_and_leaves_nothing(agent, tmp_path: Path) -> None:
    result = agent([{"twin": True, "pass": True}], pilot=None)
    assert result.returncode == 2
    assert "refused: " in result.stderr
    assert not (tmp_path / "sessions").exists() and not (tmp_path / "events" / "calls").exists()


def test_a_pilot_session_carries_the_reason_into_the_summary(agent, tmp_path: Path) -> None:
    assert agent([{"twin": True, "pass": True}], pilot="gate item j is open").returncode == 0
    [summary] = [json.loads(path.read_text()) for path in (tmp_path / "results").glob("*/summary.json")]
    assert summary["pilot"] == "gate item j is open"
    assert summary["preflight"]["reasons"] and summary["void_runs"] == 0 and summary["image_digests"] == []


def test_a_session_on_a_ready_image_is_no_pilot(agent, tmp_path: Path) -> None:
    lab = Lab(tmp_path)
    lab.entry.update(image="fake-scenario", persona_images=["scenario"])
    lab.run("a/ref", 0, [], image="example/fake-scenario:scenario")
    lab.run("a/starter", 1, ["build", "run-completes"], image="example/fake-scenario:scenario")
    assert lab.check("example/fake-scenario:scenario")["ok"]
    assert agent([{"twin": True, "pass": True}], pilot=None).returncode == 0
    [summary] = [json.loads(path.read_text()) for path in (tmp_path / "results").glob("*/summary.json")]
    assert summary["pilot"] is None and summary["preflight"]["image_digest"] == BUILD
