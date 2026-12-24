"""Tests of the citation check: it must reject each kind of broken citation."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_citations  # noqa: E402

BIB = "@misc{good2020,\n  title = {T}\n}\n"
RECORD = "### `good2020`\n\n- Read: abstract.\n- “a sentence” (abstract)\n"


def thesis(folder: Path, text="See [@good2020].", bib=BIB, record=RECORD) -> Path:
    (folder / "page.md").write_text(text)
    (folder / "references.bib").write_text(bib)
    (folder / "references-evidence.md").write_text(record)
    return folder


def test_complete_citation_passes(tmp_path):
    assert check_citations.check(thesis(tmp_path)) == ([], [], 1)


@pytest.mark.parametrize(
    ("broken", "message"),
    [
        ({"text": "[@good2020] [@ghost2021]"}, "ghost2021 has no entry"),
        ({"record": "### `good2020`\n\n- Read: abstract.\n"}, "no evidence record with a quote"),
        ({"record": "## Not verified: not cited\n\n" + RECORD}, "no evidence record with a quote"),
        ({"bib": BIB + BIB}, "good2020 appears twice"),
        ({"bib": BIB + "@misc{idle2020,\n}\n"}, "idle2020: never cited"),
        ({"record": RECORD + RECORD.replace("good", "lost")}, "lost2020: record without entry"),
    ],
)
def test_broken_citation_is_reported(tmp_path, broken, message):
    errors, _, _ = check_citations.check(thesis(tmp_path, **broken))
    assert any(message in e for e in errors)
    assert check_citations.main(["x", str(tmp_path)]) == 1


def test_open_mark_is_listed_and_does_not_fail(tmp_path, capsys):
    folder = thesis(tmp_path, text="[@good2020] `[CITE: a topic]`")
    assert check_citations.main(["x", str(folder)]) == 0
    assert "page.md: a topic" in capsys.readouterr().out


def test_the_thesis_itself():
    errors, _, cited = check_citations.check(Path(__file__).resolve().parents[2])
    assert errors == []
    assert cited > 0
