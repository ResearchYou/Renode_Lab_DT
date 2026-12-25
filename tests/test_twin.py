"""The twin in Python writes the log that VaultFront.cs wrote on Renode.

The fixtures are the front.log of the reference in run pv04-first (image pinvault:pv04-l1, PV_SEED 1001 and 1002).
Level 2: run pv08-l2-first (image pinvault:pv08-l2, PV_SEED 11). Times differ by what the emulated firmware computes; everything else must be equal, line by line.
"""

import gzip
import re
from pathlib import Path

import host_twin
import pytest
from vault_plan import Plan

ROOT = Path(__file__).resolve().parents[1]
LATEST_NS = 1_000_000  # boot and computing: far below the 100 ms and 200 ms the checks allow


def split(line: str) -> tuple[int, list[str]]:
    """Time and the rest of a log line; without the duration of an answer, which the twin has in other units."""
    kind, *rest = line.split()
    if kind == "START":
        return 0, [kind, *rest]
    return int(rest[0]), [kind, *(rest[1:3] if kind == "RESULT" else rest[1:])]


@pytest.mark.parametrize("level,seed", [(1, 1001), (1, 1002), (2, 11)])
def test_the_twin_writes_the_log_of_the_model(level, seed, tmp_path):
    packed = ROOT / f"tests/fixtures/front-reference-{'l2-' if level == 2 else ''}{seed}.log.gz"
    model = [split(line) for line in gzip.decompress(packed.read_bytes()).decode("ascii").splitlines()]
    library = host_twin.build(ROOT / f"reference/firmware-l{level}", tmp_path, level)
    twin = [split(line) for line in host_twin.log(library, Plan(seed, level))]
    assert [what for _, what in twin] == [what for _, what in model]
    assert len(model) > 1500 and {"NV", "CUT", "LATE", "FRESH", "BOLT", *(["LID", "ERASE"] if level == 2 else [])} <= {what[0] for _, what in model}
    assert all(abs(a - b) < LATEST_NS for (a, _), (b, _) in zip(twin, model))


@pytest.mark.parametrize("seed", [1001, 1002])
def test_every_analyser_answer_took_the_same_instructions(seed):
    text = gzip.decompress((ROOT / f"tests/fixtures/front-reference-{seed}.log.gz").read_bytes()).decode("ascii")
    entries = {e.n: e for e in Plan(seed).entries}
    cycles: dict[int, set[int]] = {}
    for n, count in re.findall(r"^RESULT \d+ (\d+) \d+ (\d+)", text, re.M):
        if entries[int(n)].cycle >= 0:
            cycles.setdefault(entries[int(n)].cycle, set()).add(int(count))
    assert len(cycles) == 36 and all(len(counts) == 1 for counts in cycles.values())
