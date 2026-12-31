"""scenario.yaml: the manifest the platform reads, its checks, baseline and evidence."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
for part in ("trusted/model", "trusted/tools"):
    sys.path.insert(0, str(ROOT / part))
import checks  # noqa: E402

TEXT = (ROOT / "scenario.yaml").read_text(encoding="ascii")
DOC = yaml.safe_load(TEXT)


def validator_ids():
    """The check ids the grader emits, in checks.py's table and reading order."""
    return [i for i in checks.TABLE]


def test_manifest_identity_and_shape():
    assert DOC["id"] == "cargolog"
    assert DOC["title"] == "CargoLog: a flash translation layer that survives the crane"
    assert DOC["toolchain"] == "zephyr-4.4.1"
    assert DOC["difficulty"] == 3
    assert set(DOC["levels"]) == {1, 2}
    assert set(DOC["estimated_minutes"]) == {"novice", "intermediate", "expert"}
    assert all(isinstance(v, int) and v > 0 for v in DOC["estimated_minutes"].values())
    assert 4 <= len(DOC["learning_goals"]) <= 8
    assert DOC["prerequisites"]
    hardware = " ".join(DOC["hardware"])
    assert "STM32F4" in hardware and "CargoBench" in hardware and "CN128" in hardware


def test_checks_are_the_validator_checks_in_its_order():
    assert DOC["checks"] == validator_ids()
    assert set(DOC["checks"]) == set(checks.TABLE)
    assert len(DOC["checks"]) == len(set(DOC["checks"])) == 16
    assert "trusted-inputs" in DOC["checks"] and "run-completes" in DOC["checks"]
    assert set(checks.ids(1)) <= set(DOC["checks"]) and set(checks.ids(2)) == set(DOC["checks"])


def test_baseline_is_what_the_untouched_starter_passes():
    assert DOC["baseline"] == {
        1: ["build", "trusted-inputs"],
        2: ["build", "host-tests", "trusted-inputs", "run-completes", "stored",
            "program-once", "marks", "durable", "torn", "correct", "image", "retire",
            "erases", "answer-time"],
    }
    assert "measured in cl07 step 6" in TEXT
    for level in (1, 2):
        assert set(DOC["baseline"][level]) <= set(checks.ids(level))
        assert set(DOC["baseline"][level]) <= set(DOC["checks"])
    # The calibration's scores: 2 of 24 at level 1, 28 of 33 at level 2.
    for level, score in ((1, 2), (2, 28)):
        passed = set(DOC["baseline"][level])
        total = sum(checks.TABLE[i][1] for i in checks.ids(level))
        got = sum(checks.TABLE[i][1] for i in checks.ids(level) if i in passed)
        assert (got, total) == (score, {1: 24, 2: 33}[level])
    assert "host-tests" not in DOC["baseline"][1]
    assert "answers" not in DOC["baseline"][2] and "double" not in DOC["baseline"][2]


def test_evidence_file_is_the_benchs_own_log():
    assert DOC["evidence_files"] == ["cargo.log"]
