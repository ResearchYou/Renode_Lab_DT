"""The checks of a run, for results written before validate_swarm.py could judge them."""

import re

SUITE_LABEL = "protocol, persistence, and endurance suite"
# labkit.completion's own check; the only one whose id is not made from its label.
RUN_LABEL = "The simulation runs to the end of its plan"
RUN_ID = "run-completes"
JOURNAL_LABELS = (
    "power-cut recovery never reuses a ratchet epoch",
    "flash and advertising energy stays within budget",
    "clean reboot and fresh tag store the right lease",
)
LABELS = (
    SUITE_LABEL,
    RUN_LABEL,
    "all observer gateways boot",
    "entire authorized fleet is discoverable",
    "every stable identity rotates on air",
    "unregistered clone traffic is rejected",
    "captured authorized traffic is rejected as replay",
    *JOURNAL_LABELS,
    "no firmware fatal errors",
)


# What the untouched starter passes when the twin runs (its host suite is red, so in a
# normal run these are "not run").  scenario.yaml has the same lists.
BASELINES = {
    1: (RUN_ID, "all_observer_gateways_boot", "no_firmware_fatal_errors"),  # its boot is given
    2: (RUN_ID, "all_observer_gateways_boot"),
    3: (RUN_ID, "all_observer_gateways_boot"),
}


def check_id(label: str) -> str:
    if label == RUN_LABEL:
        return RUN_ID
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:64]


def run_labels(level: int) -> list[str]:
    """Level 1 has no journal, so its checks do not exist there."""
    return [label for label in LABELS if level > 1 or label not in JOURNAL_LABELS]
