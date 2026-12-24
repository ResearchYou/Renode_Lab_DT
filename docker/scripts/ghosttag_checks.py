"""The checks of a run, for results written before validate_swarm.py could judge them."""

SUITE_LABEL = "protocol, persistence, and endurance suite"
JOURNAL_LABELS = (
    "power-cut recovery never reuses a ratchet epoch",
    "flash and advertising energy stays within budget",
    "clean reboot and fresh tag store the right lease",
)
LABELS = (
    SUITE_LABEL,
    "all observer gateways boot",
    "entire authorized fleet is discoverable",
    "every stable identity rotates on air",
    "unregistered clone traffic is rejected",
    "captured authorized traffic is rejected as replay",
    *JOURNAL_LABELS,
    "no firmware fatal errors",
)


def run_labels(level: int) -> list[str]:
    """Level 1 has no journal, so its checks do not exist there."""
    return [label for label in LABELS if level > 1 or label not in JOURNAL_LABELS]
