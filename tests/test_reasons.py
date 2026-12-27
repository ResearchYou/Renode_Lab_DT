"""The reason texts of the validator: every failed check has one, it names a job, a release and
numbers, and adding them moved no verdict and no measure on 12 seeds of every design."""
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[1] / "trusted/model")]
import cage  # noqa: E402
import verdicts  # noqa: E402


def test_verdicts_did_not_move_and_every_failed_check_has_a_reason():
    lines = []
    reasons: dict = {}
    for line, got in verdicts.rows(reasons=reasons):
        lines.append(line)
        failed = {c for c, v in got.items() if v == "fail"}
        assert set(reasons) == failed, line
        for check, texts in reasons.items():
            assert texts and all(re.search(r"\d", t) and t.endswith(" s)") for t in texts), (line, check)
        reasons.clear()
    assert lines == verdicts.DATA.read_text(encoding="ascii").splitlines()


def test_a_reason_names_job_release_value_and_limit():
    plan = cage.draw(1, 2)
    pol = next(p for p, _, _ in cage.MUTANTS_L2 if p.name == "no_budget_enforcement")
    reasons: dict = {}
    cage.evaluate(cage.simulate(plan, pol), plan, reasons)
    assert re.match(r"job \d release \d+ overruns: \d+ steps done, cut allowed from \d+ to \d+ steps",
                    reasons["budget-cut"][0])
