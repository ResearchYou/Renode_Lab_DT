"""scenario.yaml: the manifest the platform reads, its checks, baseline and evidence."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
for part in ("trusted/model", "trusted/tools"):
    sys.path.insert(0, str(ROOT / part))
import checks  # noqa: E402

DOC = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))


def validator_ids():
    """The check ids the grader emits: build, host-tests, trusted-inputs, run-completes, then the table's order."""
    ids = list(checks.TABLE)
    head = ("build", "host-tests", "run-completes")
    return list(head[:2]) + ["trusted-inputs", head[2]] + [i for i in ids if i not in head]


def test_manifest_identity_and_shape():
    assert DOC["id"] == "medpanel"
    assert DOC["toolchain"] == "zephyr-4.4.1"
    assert DOC["difficulty"] == 3
    assert set(DOC["levels"]) == {1, 2}
    assert set(DOC["estimated_minutes"]) == {"novice", "intermediate", "expert"}
    assert all(isinstance(v, int) and v > 0 for v in DOC["estimated_minutes"].values())
    assert 4 <= len(DOC["learning_goals"]) <= 8
    assert DOC["prerequisites"]
    hardware = " ".join(DOC["hardware"])
    assert "STM32F4" in hardware and "PanelPlant" in hardware


def test_checks_are_the_validator_checks_in_its_order():
    assert DOC["checks"] == validator_ids()
    assert set(DOC["checks"]) == set(checks.TABLE) | {"trusted-inputs"}
    assert len(DOC["checks"]) == len(set(DOC["checks"])) == 18
    assert "trusted-inputs" in DOC["checks"] and "run-completes" in DOC["checks"]


def test_baseline_is_what_the_untouched_starter_passes():
    assert DOC["baseline"] == {
        1: ["build", "trusted-inputs"],
        2: ["build", "host-tests", "trusted-inputs", "run-completes", "encoder", "step",
            "status", "priority"],
    }
    for level in (1, 2):
        assert set(DOC["baseline"][level]) <= set(DOC["checks"])
    assert "host-tests" not in DOC["baseline"][1]


def test_evidence_file_is_the_plants_own_log():
    assert DOC["evidence_files"] == ["panel.log"]