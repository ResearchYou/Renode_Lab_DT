"""The time limits: a token that waits 10 ms before each answer must fit, and says so in accepted/."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import judge4
import lab_results
import pytest
import token_script as ts
import token_script2 as ts2
import token_script4 as ts4

ROOT = Path(__file__).resolve().parents[1]
def level3_requests() -> int:
    requests = ts.build(1)
    cuts = ts.cut_rows(requests)
    return max(cuts[0], cuts[1] - cuts[0], len(requests) - cuts[1])


# level: (most requests the host sends in one power-up, limit in ms, patch prefix). In level 4 the host
# sends a request again when a power cut interrupts it, and nothing resets the clock.
LEVELS = {
    2: (len(ts2.build(1)), 1000 * lab_results.SESSION_2_S, "l2_"),
    3: (level3_requests(), 1000 * lab_results.POWER_ON_S, ""),
    4: (len(ts4.build(1)) + sum(len(row.cuts) for row in ts4.build(1)), 1000 * lab_results.SESSION_S, "l4_"),
}


def reference_ms(level: int) -> float:
    rows = json.loads((ROOT / "docs/margins.json").read_text())["margins"]
    return next(row["worst"] for row in rows if row["level"] == level and row["unit"] == "ms")


@pytest.mark.parametrize("level", LEVELS)
def test_ten_milliseconds_per_request_fit_with_a_quarter_to_spare_and_the_mutant_does_not(level):
    requests, limit, prefix = LEVELS[level]
    assert 1.25 * (10 * requests + reference_ms(level)) <= limit
    assert f"wait_ms({10}U)" in (ROOT / f"accepted/{prefix}waits_10ms.patch").read_text()
    (mutant,) = (ROOT / "tests/mutations").glob(f"{prefix}waits_*ms.patch")
    wait = int(re.search(r"wait_ms\((\d+)U\)", mutant.read_text())[1])
    assert mutant.stem == f"{prefix}waits_{wait}ms"
    # Its last wait has not ended when the power goes off, so the last request is not half done.
    assert requests * wait + reference_ms(level) - 1 > limit and (requests - 1) * wait + reference_ms(level) < limit


@pytest.mark.parametrize("level, folder", [(2, "problem-l2"), (3, "problem"), (4, "problem-l4")])
def test_the_statement_allows_the_wait_and_names_the_nearest_one_that_is_too_long(level, folder):
    requests, limit, _ = LEVELS[level]
    text = " ".join((ROOT / "ide" / folder / "problem.md").read_text().split())
    assert "wait 10 ms before each" in text
    too_long = int(re.search(r"(\d+) ms is too long", text)[1])
    assert requests * too_long + reference_ms(level) > limit >= requests * (too_long - 1) + reference_ms(level)


def test_a_token_that_answers_all_but_the_last_request_of_level_4_fails_only_what_hangs_on_it(tmp_path):
    import twin
    rows = ts4.build(1)
    log = twin.session4(twin.build(ROOT / "reference/firmware-l4", tmp_path, arm=True, host="twin_nor.c"), rows, tmp_path / "o")
    late = log[:log.index(f"IN row={len(rows)} ")] + twin.end_line(4, lab_results.SESSION_S)
    assert {v.name for v in judge4.judge(rows, late) if not v.passed} == {"ANSWERS", "CUT_BACK_AGAIN", "LAST_EIGHT_REFUSED"}


@pytest.mark.parametrize("level, firmware", [(2, "firmware-l2"), (3, "firmware"), (4, "firmware-l4")])
def test_the_accepted_tokens_are_right_apart_from_the_time_they_take(level, firmware, tmp_path):
    import twin
    subprocess.run(["cp", "-R", str(ROOT / "reference"), str(tmp_path)], check=True)
    patch = ROOT / f"accepted/{LEVELS[level][2]}waits_10ms.patch"
    subprocess.run(["patch", "-s", "-p1", "-d", str(tmp_path), "-i", str(patch)], check=True)
    judged = {2: twin.verdicts2, 3: twin.verdicts, 4: twin.verdicts4}[level]
    assert twin.failed(judged(tmp_path / "reference" / firmware, 1, arm=True)) == []
