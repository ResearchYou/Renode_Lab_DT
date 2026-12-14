"""Tests for the Python reference of the lab filters."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import filters_ref  # noqa: E402  (needs the path above)

SCRIPT = Path(filters_ref.__file__)

PUBLISHED_SAMPLES = "500,506,612,520,785,532,340,650,545,498"
PUBLISHED_SUMMARY = (
    "SUMMARY threshold_keep=8 threshold_drop=2 model_keep=6 model_drop=4 disagreements=2"
)


def run_script(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args], check=True, capture_output=True, text=True
    )
    return result.stdout


def test_published_samples_give_todays_expected_lines() -> None:
    lines = filters_ref.expected_lines(
        [int(value) for value in PUBLISHED_SAMPLES.split(",")], filters_ref.load_constants()
    )

    assert "THRESHOLD seq=4 decision=DROP" in " ".join(lines)
    assert "THRESHOLD seq=6 decision=DROP" in " ".join(lines)
    assert "MODEL seq=2 decision=DROP" in " ".join(lines)
    assert "MODEL seq=7 decision=DROP" in " ".join(lines)
    assert [line for line in lines if line.startswith("DISAGREE ")] == [
        "DISAGREE seq=2 threshold=KEEP model=DROP",
        "DISAGREE seq=7 threshold=KEEP model=DROP",
    ]
    assert lines[-1] == PUBLISHED_SUMMARY
    assert len(lines) == 10 * 3 + 2 + 1
    assert "SAMPLE seq=0 value=500" in lines


def test_keep_prints_the_new_previous_value() -> None:
    lines = filters_ref.expected_lines([500, 510], filters_ref.load_constants())

    assert "THRESHOLD seq=0 decision=KEEP previous=500 value=500"
    assert "THRESHOLD seq=1 decision=KEEP previous=510 value=510"


def test_gen_is_deterministic_per_seed() -> None:
    first = run_script("gen", "--seed", "42")
    assert first == run_script("gen", "--seed", "42")
    assert first.splitlines() == [line for line in first.splitlines() if line]
    assert len(first.strip().split(",")) == filters_ref.GEN_SAMPLES


def test_gen_meets_its_conditions_for_seeds_0_to_199() -> None:
    constants = filters_ref.load_constants()

    for seed in range(200):
        samples = filters_ref.generate_stream(seed, constants)
        assert filters_ref.meets_stream_conditions(samples, constants), seed


def read_define(path: Path, name: str) -> int:
    text = path.read_text(encoding="utf-8")
    return int(re.search(rf"^#define\s+{name}\s+\(?(-?\d+)\)?\s*$", text, re.MULTILINE).group(1))


def test_constants_are_read_from_the_files() -> None:
    payload = Path(filters_ref.__file__).resolve().parent.parent.parent
    header = payload / "firmware" / "model_weights.h"
    reference = payload / "reference" / "firmware" / "main.c"
    constants = filters_ref.load_constants()

    assert constants["MODEL_WEIGHT_ABS_JUMP_Q0"] == read_define(header, "MODEL_WEIGHT_ABS_JUMP_Q0")
    assert constants["THRESHOLD_MAX_JUMP"] == read_define(reference, "THRESHOLD_MAX_JUMP")


def test_parse_samples_rejects_more_than_64_values() -> None:
    with pytest.raises(SystemExit):
        filters_ref.parse_samples(",".join(["500"] * 65))

def test_fallback_limits_equal_the_reference() -> None:
    # The image ships no reference/, so the validator uses FALLBACK_LIMITS there.
    for name, value in filters_ref.FALLBACK_LIMITS.items():
        assert filters_ref._numbered_define(filters_ref.REFERENCE_MAIN, name) == value, name


def test_weights_never_come_from_the_participant_workspace() -> None:
    # /workspace/firmware is the participant's upload; its model_weights.h is editable.
    assert all(not str(path).startswith("/workspace/firmware/") for path in filters_ref.WEIGHTS_CANDIDATES)
    assert filters_ref.WEIGHTS_CANDIDATES[0] == Path("/workspace/firmware_seed/model_weights.h")
