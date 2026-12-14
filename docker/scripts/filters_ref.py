#!/usr/bin/env python3
"""Expected UART lines of the sensor filter lab, computed the way the reference firmware does.

The constants are read from reference/firmware/main.c and firmware/model_weights.h at run
time, so the two implementations cannot drift apart.

    docker/scripts/filters_ref.py expect --samples 500,506,612,520,785,532,340,650,545,498
    docker/scripts/filters_ref.py gen --seed 42
"""

from __future__ import annotations

import argparse
import random
import re
from pathlib import Path

# Constants in firmware/model_weights.h come from the first source root that has them. The
# reference main.c is optional: the repository has it, a run that uploads only a firmware
# directory does not, and then the threshold limits fall back to their reference values.
_HERE = Path(__file__).resolve()
SOURCE_ROOTS = (
    _HERE.parent.parent.parent,
    Path("/workspace/firmware"),
    Path("/workspace/firmware/firmware"),
)
# Kept equal to reference/firmware/main.c: only used where that file is not shipped.
FALLBACK_LIMITS = {"THRESHOLD_MIN_VALUE": 350, "THRESHOLD_MAX_VALUE": 750, "THRESHOLD_MAX_JUMP": 220}


def source_file(*parts: str) -> Path:
    for root in SOURCE_ROOTS:
        candidate = root.joinpath(*parts)
        if candidate.is_file():
            return candidate
    raise SystemExit(f"{'/'.join(parts)} not found under {', '.join(map(str, SOURCE_ROOTS))}")


MAX_SAMPLES = 64
GEN_SAMPLES = 10
GEN_SPREAD_LO = 420
GEN_SPREAD_HI = 580
GEN_LEAD_SAMPLES = 3
GEN_OUTLIER_LOW_LO = 310
GEN_OUTLIER_LOW_HI = 345
GEN_OUTLIER_HIGH_LO = 755
GEN_OUTLIER_HIGH_HI = 790
GEN_JUMP_LOW_LO = 360
GEN_JUMP_LOW_HI = 400
GEN_JUMP_HIGH_LO = 610
GEN_JUMP_HIGH_HI = 650
GEN_OUTLIER_LOW = 350
GEN_OUTLIER_HIGH = 750


def _numbered_define(path: Path, name: str) -> int:
    """Return the integer value of ``#define name value`` in ``path``."""
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^#define\s+{name}\s+\(?(-?\d+)\)?\s*$", text, re.MULTILINE)
    if match is None:
        raise SystemExit(f"constant {name} not found in {path}")
    return int(match.group(1))


def load_constants() -> dict[str, int]:
    """Read every constant the filters need from the reference sources."""
    names = (
        "MODEL_INITIAL_VALUE",
        "MODEL_CENTER_VALUE",
        "MODEL_BIAS_Q0",
        "MODEL_WEIGHT_ABS_CENTER_Q0",
        "MODEL_WEIGHT_ABS_JUMP_Q0",
        "MODEL_KEEP_THRESHOLD_Q0",
    )
    model_header = source_file("firmware", "model_weights.h")
    constants = {name: _numbered_define(model_header, name) for name in names}
    reference_c = next(
        (root / "reference" / "firmware" / "main.c" for root in SOURCE_ROOTS), FALLBACK_LIMITS
    )
    if reference_c.is_file():
        constants.update({name: _numbered_define(reference_c, name) for name in FALLBACK_LIMITS})
    else:
        constants.update(FALLBACK_LIMITS)
    return constants


def parse_samples(text: str) -> list[int]:
    values = [int(part) for part in text.split(",") if part.strip()]
    if not 1 <= len(values) <= MAX_SAMPLES:
        raise SystemExit(f"need 1 to {MAX_SAMPLES} samples, got {len(values)}")
    for value in values:
        if not -32768 <= value <= 32767:
            raise SystemExit(f"sample {value} does not fit into an int16")
    return values


def threshold_keeps(value: int, previous_kept: int, constants: dict[str, int]) -> bool:
    if value < constants["THRESHOLD_MIN_VALUE"] or value > constants["THRESHOLD_MAX_VALUE"]:
        return False
    return abs(value - previous_kept) <= constants["THRESHOLD_MAX_JUMP"]


def model_score(value: int, previous_kept: int, constants: dict[str, int]) -> int:
    abs_center = abs(value - constants["MODEL_CENTER_VALUE"])
    abs_jump = abs(value - previous_kept)
    return (
        constants["MODEL_BIAS_Q0"]
        + constants["MODEL_WEIGHT_ABS_CENTER_Q0"] * abs_center
        + constants["MODEL_WEIGHT_ABS_JUMP_Q0"] * abs_jump
    )


def expected_lines(samples: list[int], constants: dict[str, int]) -> list[str]:
    """Mirror the reference firmware loop, including its line formats and printing order."""
    threshold_previous = constants["MODEL_INITIAL_VALUE"]
    model_previous = constants["MODEL_INITIAL_VALUE"]
    keep = {"threshold": 0, "model": 0}
    drop = {"threshold": 0, "model": 0}
    disagreements = 0
    lines: list[str] = []

    for seq, value in enumerate(samples):
        lines.append(f"SAMPLE seq={seq} value={value}")

        threshold_decision = threshold_keeps(value, threshold_previous, constants)
        if threshold_decision:
            keep["threshold"] += 1
            threshold_previous = value
        else:
            drop["threshold"] += 1
        lines.append(
            f"THRESHOLD seq={seq} decision={_word(threshold_decision)} "
            f"previous={threshold_previous} value={value}"
        )

        score = model_score(value, model_previous, constants)
        model_decision = score >= constants["MODEL_KEEP_THRESHOLD_Q0"]
        if model_decision:
            keep["model"] += 1
            model_previous = value
        else:
            drop["model"] += 1
        lines.append(
            f"MODEL seq={seq} decision={_word(model_decision)} score={score} "
            f"previous={model_previous} value={value}"
        )

        if threshold_decision != model_decision:
            disagreements += 1
            lines.append(
                f"DISAGREE seq={seq} threshold={_word(threshold_decision)} "
                f"model={_word(model_decision)}"
            )

    lines.append(
        f"SUMMARY threshold_keep={keep['threshold']} threshold_drop={drop['threshold']} "
        f"model_keep={keep['model']} model_drop={drop['model']} disagreements={disagreements}"
    )
    return lines


def _word(decision: bool) -> str:
    return "KEEP" if decision else "DROP"


def meets_stream_conditions(samples: list[int], constants: dict[str, int]) -> bool:
    """A usable stream has a range outlier and a jump the threshold keeps but the model drops."""
    threshold_previous = constants["MODEL_INITIAL_VALUE"]
    model_previous = constants["MODEL_INITIAL_VALUE"]
    has_outlier = False
    has_borderline_jump = False
    kept_both = 0

    for value in samples:
        if value < GEN_OUTLIER_LOW or value > GEN_OUTLIER_HIGH:
            has_outlier = True

        threshold_decision = threshold_keeps(value, threshold_previous, constants)
        model_decision = model_score(value, model_previous, constants) >= constants["MODEL_KEEP_THRESHOLD_Q0"]
        if threshold_decision and not model_decision:
            has_borderline_jump = True
        if threshold_decision:
            threshold_previous = value
        if model_decision:
            model_previous = value
        if threshold_decision and model_decision:
            kept_both += 1

    return has_outlier and has_borderline_jump and kept_both >= 4


def _draw_stream(rng: random.Random) -> list[int]:
    """One draw: a calm run near 500, an outlier, a jump the model rejects, calm again.

    Plain uniform draws almost never carry such a jump. Each step towards the centre
    still earns 6 points, so a step the model rejects needs a large jump near the edge
    of the range. The order below keeps the stream readable (an outlier, then a
    borderline jump, exactly like the published samples) whatever the seed.
    """
    samples = [rng.randint(GEN_SPREAD_LO, GEN_SPREAD_HI)]
    samples += [rng.randint(GEN_SPREAD_LO, GEN_SPREAD_HI) for _ in range(GEN_LEAD_SAMPLES)]
    samples.append(rng.choice([rng.randint(GEN_OUTLIER_LOW_LO, GEN_OUTLIER_LOW_HI),
                               rng.randint(GEN_OUTLIER_HIGH_LO, GEN_OUTLIER_HIGH_HI)]))
    samples.append(rng.randint(GEN_SPREAD_LO, GEN_SPREAD_HI))
    samples.append(rng.choice([rng.randint(GEN_JUMP_LOW_LO, GEN_JUMP_LOW_HI),
                               rng.randint(GEN_JUMP_HIGH_LO, GEN_JUMP_HIGH_HI)]))
    while len(samples) < GEN_SAMPLES:
        samples.append(rng.randint(GEN_SPREAD_LO, GEN_SPREAD_HI))
    return samples


def generate_stream(seed: int, constants: dict[str, int]) -> list[int]:
    """Draw ten samples until the stream meets all three conditions."""
    rng = random.Random(seed)
    while True:
        samples = _draw_stream(rng)
        if meets_stream_conditions(samples, constants):
            return samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    expect = sub.add_parser("expect", help="print the expected lines for a sample list")
    expect.add_argument("--samples", required=True, help="comma-separated int16 values")

    gen = sub.add_parser("gen", help="print ten generated samples")
    gen.add_argument("--seed", required=True, type=int)

    args = parser.parse_args()
    constants = load_constants()

    if args.command == "expect":
        for line in expected_lines(parse_samples(args.samples), constants):
            print(line)
        return 0

    print(",".join(str(value) for value in generate_stream(args.seed, constants)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())