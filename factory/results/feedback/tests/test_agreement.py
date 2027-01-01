"""The agreement numbers: kappa against a table worked by hand, and the record that is committed."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agreement  # noqa: E402

HEAD = "sample,scenario,session,index,minutes,resolved_by,what,first_reader_code,second_reader_code\n"


def test_kappa_against_a_table_worked_by_hand():
    # 20 + 15 equal of 50; the first reader says wording 25 times, the second 30 times:
    # by chance (25 * 30 + 25 * 20) / 2500 = 0.5, so kappa = (0.7 - 0.5) / 0.5
    pairs = ([("wording", "wording")] * 20 + [("wording", "difficulty")] * 5
             + [("difficulty", "wording")] * 10 + [("difficulty", "difficulty")] * 15)
    m = agreement.measure(pairs, draws=200)
    assert (m["points"], m["equal"], m["kappa"]) == (50, 35, 0.4)
    assert m["interval"][0] < 0.4 < m["interval"][1]
    assert m["different"] == [["difficulty", "wording", 10], ["wording", "difficulty", 5]]


def test_an_unknown_code_is_refused(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text(HEAD + "s,tank,t1,0,5,,x,wording,wordign\n")
    with pytest.raises(ValueError, match="wordign"):
        agreement.load(path)


def test_the_committed_record_gives_the_numbers_of_the_codebook():
    text = (agreement.AGREEMENT_FILE.parent / "CODEBOOK.md").read_text("utf-8")
    for name, pairs in agreement.load(agreement.AGREEMENT_FILE).items():
        m = agreement.measure(pairs, draws=200)
        assert f"| `{name}` | {m['points']} | {m['equal']} | {m['kappa']:.3f} |" in text
