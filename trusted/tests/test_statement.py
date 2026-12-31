"""The participant statement: rendered text, its rules and its glossary."""
from __future__ import annotations

import re
import subprocess

import pytest
from conftest import ROOT


def rule(text: str, number: int) -> str:
    """The text of one numbered rule of the common statement."""
    start = text.index(f"\n{number}. **")
    end = text.find(f"\n{number + 1}. **", start + 1)
    return text[start:] if end < 0 else text[start:end]


def test_the_initial_0x300_fields_are_computed_from_the_reference_and_stated_in_rule_2():
    """The initial frame has the values the reference's gw_cluster_build gives on the host."""
    binary = ROOT / "trusted/tests/gw_cli"
    subprocess.run(["make", "-C", str(ROOT / "trusted/tests"), "-s", "gw_cli"], check=True)
    out = subprocess.run([str(binary)], input="B 0\n", capture_output=True, text=True,
                         check=True).stdout.split()
    assert out[0] == "B"
    # B SpeedValid DispSpeed SoC BattLow BrakeWarn PackPower timed_out
    table = dict(zip(("SpeedValid", "DispSpeed", "SoC", "BattLow", "BrakeWarn", "PackPower"),
                     (int(value) for value in out[1:7])))
    assert table == {"SpeedValid": 0, "DispSpeed": 0, "SoC": 0, "BattLow": 1,
                     "BrakeWarn": 0, "PackPower": 0}
    text = rule((ROOT / "ide/problem/problem.md").read_text(), 2)
    match = re.search(r"\*\*Before the first accepted frame of a source\*\*(.*?)(?:\n   - |\Z)",
                      text, re.S)
    assert match, "rule 2 needs a field-by-field sentence for the state before the first frame"
    sentence = match.group(1)
    for field, value in table.items():
        assert re.search(rf"`{field}`\s*\**{value}\b", sentence), (field, value, sentence)


STARTERS = {1: "firmware", 2: "firmware-l2", 3: "firmware-l3"}
RENDER = ROOT / "docker/scripts/render_statement.py"


def render(level: int, tmp_path) -> str:
    out = tmp_path / f"level{level}.md"
    subprocess.run([str(RENDER), str(level), str(ROOT / "ide/problem"), str(out)], check=True)
    return out.read_text()


def own_todo_markers(level: int) -> set[str]:
    markers = set()
    tree = ROOT / STARTERS[level]
    for path in sorted(tree.rglob("*")):
        if path.is_file() and path.suffix in (".c", ".h"):
            for body in re.findall(r"TODO\(([^)]*)\)", path.read_text()):
                later = re.search(r"level\s+(\d+)", body)
                if not (later and int(later.group(1)) > level):
                    markers.add(f"TODO({body})")
    return markers


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_rendered_statement_opens_with_what_is_the_levels_own(level, tmp_path):
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    assert "render_statement.py" in dockerfile
    text = render(level, tmp_path)
    own_at = text.index("### What you write at this level")
    given_at = text.index("### What is given and already works")
    graded_at = text.index("### What is graded")
    story_at = text.index("## Story")
    assert text.index("# VanGate") < own_at < given_at < graded_at < story_at
    own_section = text[own_at:given_at]
    markers = own_todo_markers(level)
    assert markers
    for marker in sorted(markers):
        assert marker in own_section, (level, marker)
    if level > 1:
        heading = f"## Given code from levels 1 to {level - 1}: already written, stays graded"
        assert heading in text
        lower = text[text.index(heading):]
        assert "you write" not in lower.lower()
        for lower_level in range(1, level):
            assert f"### Level {lower_level}:" in lower
            assert f"Level {lower_level}'s work" in lower


TERMS = {
    "DLC": ["DLC"],
    "E2E": ["E2E"],
    "CRC": ["CRC", "CRC-8", "SAE J1850"],
    "ISO 15765-2": ["ISO 15765-2", "ISO-TP"],
    "UDS": ["UDS"],
    "NRC": ["NRC"],
    "DID": ["DID"],
    "P2": ["P2"],
    "S3": ["S3"],
    "STmin": ["STmin"],
    "BS": ["BS"],
    "flow control": ["flow control"],
    "alive counter": ["alive counter"],
    "xorshift32": ["xorshift32"],
    "Motorola bit numbering": ["Motorola"],
    "Intel bit numbering": ["Intel"],
    "PCI": ["PCI"],
}


def glossary(text: str) -> tuple[str, int]:
    match = re.search(r"^## Words used here\n(.*?)(?=^## )", text, re.S | re.M)
    assert match, "the rendered statement needs a 'Words used here' table near the top"
    return match.group(1), match.start()


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_term_is_defined_with_an_example_before_its_first_use(level, tmp_path):
    text = render(level, tmp_path)
    table, table_at = glossary(text)
    rows = {}
    for line in table.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0] not in ("Term", "---"):
            rows[cells[0]] = cells
    assert rows, "the Words used here table needs rows"
    outside = text[:table_at] + text[table_at + len(table):]
    for canonical, aliases in TERMS.items():
        matching = [row for term, row in rows.items()
                    if any(alias.lower() in term.lower() for alias in aliases)]
        assert matching, (level, canonical, "no row in Words used here")
        term, meaning, example = matching[0]
        assert len(meaning) >= 30, (level, canonical, meaning)
        assert re.search(r"\d", example), (level, canonical, "the example needs a number on the wire")
        for alias in aliases:
            pattern = rf"(?<![A-Za-z0-9_]){re.escape(alias)}(?![A-Za-z0-9_])"
            flags = 0 if alias in ("DLC", "E2E", "CRC", "CRC-8", "UDS", "NRC", "DID", "P2",
                                   "S3", "BS", "PCI", "ISO 15765-2", "ISO-TP") else re.I
            first = re.search(pattern, outside, flags)
            if first:
                position = first.start() if first.start() < table_at else first.start() + len(table)
                assert table_at < position, (level, alias, "used before the table")


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_rendering_says_both_budget_and_jump_rules(level, tmp_path):
    text = render(level, tmp_path)
    assert "A run has a budget of 240 s of processor time" in text
    assert ("A run stopped by its\nprocessor budget fails only when it had done less than half of its planned time; "
            "from half on the lab\nrepeats it and nobody is blamed.") in text
    assert ("A run also ends at once, and fails, when your code jumps to an\naddress where the chip has neither "
            "RAM nor flash; the report names the address.") in text
    row = next(line for line in text.splitlines() if line.startswith("| `run-completes` |"))
    assert "less than half of its planned time" in row and "from half on the lab repeats it" in row


def test_the_order_of_27_nrcs_and_the_scope_of_s3_match_the_model(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "trusted/common"))
    import vg_uds_ref

    server = vg_uds_ref.UdsServer(1)
    server.handle(1_000_000, bytes([0x10, 0x03]))
    t = 1_100_000
    for attempt in range(3):
        seed = int.from_bytes(server.handle(t, bytes([0x27, 0x01]))[2:], "big")
        wrong = vg_uds_ref.seed_key(seed) ^ 1
        server.handle(t + 50_000, bytes([0x27, 0x02]) + wrong.to_bytes(4, "big"))
        t += 100_000
    # During the lockout: length first, then subfunction, then the lockout before the seed check.
    assert server.handle(t + 10_000, bytes([0x27, 0x01]))[2] == 0x37
    assert server.handle(t + 10_000, bytes([0x27, 0x02, 0, 0, 0, 0]))[2] == 0x37
    assert server.handle(t + 10_000, bytes([0x27, 0x01, 0]))[2] == 0x13
    assert server.handle(t + 10_000, bytes([0x27, 0x02, 0, 0, 0, 0, 0]))[2] == 0x13
    assert server.handle(t + 10_000, bytes([0x27]))[2] == 0x13
    assert server.handle(t + 10_000, bytes([0x27, 0x03]))[2] == 0x12
    # S3 ends the session and forgets the seed, but does not clear unlocked; 10 03 locks again.
    t += 3_000_000
    seed = int.from_bytes(server.handle(t, bytes([0x27, 0x01]))[2:], "big")
    assert server.handle(t + 10_000, bytes([0x27, 0x02]) + vg_uds_ref.seed_key(seed).to_bytes(4, "big")) == bytes([0x67, 0x02])
    assert server.unlocked
    after_s3 = t + 10_000 + 5_000_001
    assert server.handle(after_s3, bytes([0x2E, 0xD0, 0x10, 0, 5]))[2] == 0x7F
    assert server.session == 1 and server.unlocked and not server.seed_valid
    assert server.handle(after_s3 + 10_000, bytes([0x10, 0x03])) == bytes([0x50, 0x03])
    assert not server.unlocked

    text = render(3, tmp_path)
    order = next(p for p in text.split("\n\n") if "Order of the negative answers" in p)
    assert "Length is checked first" in order
    assert "`7F 27 13`" in order and "even during the" in order
    assert "`7F 27 12`" in order
    assert "`7F 27 37` before the seed check" in order
    assert "`27 02` without a seed during the" in order and "`7F 27 37`, not `7F 27 22`" in order
    s3 = next(p for p in text.split("\n\n") if "End of a session (S3)" in p)
    assert "default session again" in s3 and "seed is forgotten" in s3
    assert "does not clear the unlocked flag or the wrong-key count" in s3


def test_hint_3_uses_the_codec_headers_unit_for_pack_power():
    header = (ROOT / "firmware/include/vg_codec.h").read_text()
    assert "pack_power_kw; /* 1 kW, signed */" in header
    hints = (ROOT / "docs/hints.md").read_text()
    hint3 = hints.split("3. **Rounding and signed values (R2).**", 1)[1].split("\n4. **", 1)[0]
    assert "0.01 kW" not in hint3
    assert "1 kW" in hint3


def image_files(level: int, tmp_path) -> dict[str, str]:
    """Paths under the image's /workspace or /tmp after the Dockerfile's COPY and RUN."""
    import shlex
    files: dict[str, str] = {}
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    for line in dockerfile.splitlines():
        if line.startswith("COPY "):
            parts = shlex.split(line)[1:]
            sources, dest = parts[:-1], parts[-1]
            absolute = dest.startswith("/")
            dest_key = dest.lstrip("/") if absolute else dest
            if not dest_key.endswith("/"):
                dest_key += "/" if len(sources) > 1 else ""
            for source in sources:
                path = ROOT / source
                if source.endswith("/"):
                    for item in sorted(path.rglob("*")):
                        if item.is_file():
                            files[(dest_key + item.relative_to(path).as_posix()).lstrip("/")] = \
                                str(item.relative_to(ROOT))
                else:
                    target = dest_key + path.name if dest_key.endswith("/") or len(sources) > 1 else dest_key
                    files[target.lstrip("/")] = str(path.relative_to(ROOT))
    # The statement is rendered into problem_seed/problem.md and /tmp is cleared afterwards.
    files = {key: value for key, value in files.items()
             if not key.startswith("tmp/problem/") and key != "tmp/render_statement.py"}
    files["problem_seed/problem.md"] = render(level, tmp_path)
    return files


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_image_ships_no_hint_file_to_the_participant(level, tmp_path):
    files = image_files(level, tmp_path)
    assert "problem_seed/vangate.dbc" in files
    assert "problem_seed/problem.md" in files
    assert not [name for name in files if "hint" in name.lower()], \
        [name for name in files if "hint" in name.lower()]
    assert "## Hint" not in files["problem_seed/problem.md"]
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    for line in dockerfile.splitlines():
        if line.startswith("COPY "):
            assert "hint" not in line.lower(), line
    text = render(level, tmp_path)
    assert "instructor" in text and "not in this workspace" in text
    assert "hints.md" not in text


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_hints_are_per_level_in_the_persona_harness_form(level):
    path = ROOT / f"docs/hints-l{level}.md"
    text = path.read_text()
    headings = re.findall(r"^## Hint (\d+): (.+)$", text, re.M)
    assert len(headings) >= 8
    assert [int(number) for number, _ in headings] == list(range(1, len(headings) + 1))
    assert len({title.strip() for _, title in headings}) == len(headings)
    bodies = re.split(r"^## Hint \d+: .+$", text, flags=re.M)[1:]
    assert len(bodies) == len(headings) and all(len(body.strip()) > 40 for body in bodies)
    hint3 = re.search(r"^## Hint 3: .*?\n(.*?)(?=^## Hint |\Z)", text, re.S | re.M).group(1)
    assert "0.01 kW" not in hint3 and "1 kW" in hint3
    if level >= 2:
        assert "ISO 15765-2" in text or "flow control" in text
    if level >= 3:
        assert "xorshift32" in text and "S3" in text and ("lockout" in text or "security" in text.lower())
