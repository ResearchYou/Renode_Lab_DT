"""include/turnkeeper.h holds every name of SPEC section 7."""
import re
from pathlib import Path

HUB = Path.home() / "Renode_Lab_DT-factory/factory/plans/turnkeeper"    # the SPEC lives there
HEADER = Path(__file__).resolve().parents[1] / "firmware/include/turnkeeper.h"
NAME = re.compile(r"\bTK_\w+|\btk_\w+")


def section7():
    text = (HUB / "SPEC.md").read_text(encoding="utf-8")
    part = text.split("## 7. Interface the student must not change", 1)[1]
    return part.split("```c", 1)[1].split("```", 1)[0]


def test_names_of_section_7():
    code = re.sub(r"/\*.*?\*/", "", section7(), flags=re.S)
    want = set(NAME.findall(code))
    assert len(want) > 25
    have = set(NAME.findall(re.sub(r"/\*.*?\*/", "", HEADER.read_text(), flags=re.S)))
    assert want - have == set()


def test_declarations_match_section_7():
    """Each declaration of the spec stands in the header, comments and spacing aside."""
    def squeeze(text):
        return re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))

    header = squeeze(HEADER.read_text())
    for line in section7().splitlines():
        stmt = squeeze(line)
        assert stmt in header, line
