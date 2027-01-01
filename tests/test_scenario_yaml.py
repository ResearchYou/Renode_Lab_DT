"""scenario.yaml: the manifest the platform reads, its checks, baseline and evidence."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import checks  # noqa: E402

DOC = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="ascii"))


def test_manifest_identity_and_shape():
    assert DOC["id"] == "raillock"
    assert DOC["title"] == "RailLock: the interlocking of a passing loop"
    grade = (ROOT / "trusted/tools/grade.py").read_text(encoding="ascii")
    assert f'"{DOC["title"]}"' in grade
    assert DOC["toolchain"] == "zephyr-4.4.1" and DOC["difficulty"] == 3
    assert set(DOC["levels"]) == {1, 2}
    assert set(DOC["estimated_minutes"]) == {"novice", "intermediate", "expert"}
    assert 4 <= len(DOC["learning_goals"]) <= 8 and DOC["prerequisites"]
    hardware = " ".join(DOC["hardware"])
    assert "STM32F4" in hardware and "InterlockingPlant" in hardware


def test_checks_are_the_validator_checks_in_its_order():
    assert DOC["checks"] == list(checks.TABLE)
    assert set(checks.ids(2)) == set(DOC["checks"])


def test_baseline_is_what_the_untouched_starter_passes():
    # The untouched starters' scores: 2 of 24 at level 1, 11 of 30 at level 2.
    for level, score, total in ((1, 2, 24), (2, 11, 30)):
        passed = DOC["baseline"][level]
        assert set(passed) <= set(checks.ids(level))
        assert passed == [i for i in DOC["checks"] if i in passed]
        assert sum(checks.TABLE[i][1] for i in checks.ids(level)) == total
        assert sum(checks.TABLE[i][1] for i in passed) == score
    assert "host-tests" not in DOC["baseline"][1]


def test_evidence_file_is_the_yards_own_log():
    assert DOC["evidence_files"] == ["rail.log"]
