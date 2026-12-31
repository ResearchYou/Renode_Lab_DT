"""host_case_survey.py: a suite whose drawn case can repeat a fixed one, one that cannot, and one that ends in an error."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host_case_survey as survey  # noqa: E402

SUITE = '''from collections import namedtuple
Case = namedtuple("Case", "id")
def cases(rng, level=1):
    return [Case("of-0"), Case(f"of-{{rng.randrange({low}, 4)}}")][:{keep}] + [Case("last")] * (level == 1)
'''


def tree(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "demo/trusted/native/suite.py"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return tmp_path / "demo"


def test_a_drawn_id_that_can_be_a_fixed_one_is_found(tmp_path):
    got = survey.survey(tree(tmp_path, SUITE.format(low=0, keep=2)), 1, 0.2)
    assert 0 < got["red"] < got["draws"] and list(got["what"]) == ["id of-0"]


def test_a_drawn_id_of_its_own_is_only_listed(tmp_path):
    got = survey.survey(tree(tmp_path, SUITE.format(low=1, keep=2)), 1, 0.2)
    assert (got["red"], got["drawn"]) == (0, [3, ["of-1", "of-2", "of-3"]])


@pytest.mark.parametrize(("text", "word"), [("def cases(rng):\n    raise KeyError(rng.randrange(1, 2))\n", "KeyError: 1")])
def test_a_draw_that_ends_in_an_error_is_red(tmp_path, text, word):
    assert list(survey.survey(tree(tmp_path, text), 1, 0.1)["what"]) == [word]


def test_a_suite_that_cannot_be_read_is_said(tmp_path):
    assert "error" in survey.survey(tree(tmp_path, "import no_such_module\n"), 1, 0.1)


def test_a_suite_of_another_kind_is_no_error(tmp_path):
    assert survey.survey(tree(tmp_path, "def judge(box):\n    return None\n"), 1, 0.1) == {"none": True}
