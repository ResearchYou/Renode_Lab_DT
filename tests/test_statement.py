"""The two statements: section references, terms of the checks, TODO numbers, promised commands."""
from __future__ import annotations

import ast
import random
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "native"))
import checks  # noqa: E402
import suite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATEMENTS = {1: ROOT / "ide" / "problem" / "problem.md", 2: ROOT / "levels" / "2" / "problem" / "problem.md"}
STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels" / "2" / "firmware"}

# Plain English: function words, common verbs and everyday words a reader already knows.
PLAIN = set("""
a an the and or not no of in on at to for from by with without into over under than then that this these those
it its is are was were be been being can may must does do did has have had will would should could there their
they them we you your our as if when while which who whom whose what where how why so but also only just more
most less least some any each every all both either neither other another same such one two three four five six
seven eight nine ten out up down off back onto per via appears belongs called cover differs during fewer follows
having instead kept later many meanwhile none nor numbered order owned parsed polling prefix reaching saw serving
size skip starving things took takes reports seen nobody finish problems directory free clear match reaches
counts domain accepts accept accepted act acts add adds added addresses after again against ahead all along already
block board connects grader inside judged outstanding promptly pure simulation unchanged valid
although always among another answer answered answers any anything around ask asked asks away back based because
become becomes been before begin begins behind being below beside besides between beyond both bring brings broad
broken build builds built but by call calls came can cannot case cases cause certain change changes check checks
choose chose clear close closed closes come comes common complete completes connected connecting connection
connections console contains continue continues copy copied correct correctly count counted create creates data
dead deal death decide decides default depends describe describes detail details device devices did different
directly do does done down draw drawn draws drop dropped drops due during each earlier early either else end
ended ends enough enter error errors even event events ever every exactly example except exists fail failed fails
failure failures fall far fast fewer field fields file files fill filled final find finds first firsts fixed
flow follow following follows for force form forms forward forwarded forwards found from full further gateway get
gets given gives go goes going good got graph great group had half hand handle handled happens hard has has not
have having he hear heard held help her here high him his hold holds home how however id idea if in include
included includes including increase into is issue it item items its itself just keep keeping keeps kept kind
kinds know known large last late later least left length lengths less let lets level levels lie like likely
line lines list listed listen listener little live local long look looks loop low lower made main make makes
many match matches max may mean means measure measured meets might min mind mine minute model models more most
move moved moves much must name named names near need needed needs neither never new next no nobody none nor not
note nothing notice now number numbered numbers of off often old on once one only open opened opens or order
ordered other others our out over own page pair pairs part partial parts pass passed passes past path pattern
per percent place places plan plans play please point points poll polls portion possible power practice present
press pretty previous previously print printed prints probably problem problems process produce program proper
provide pull put question quick quickly quiet quite range rate reach reached reaches read reading reads ready real
reason receive received receives record recorded records red reduce reference references remain remains remove
removed removes repeat repeated repeats replace replaced replaces reply replies report reported reports request
requests require required requires response responses rest result results return returned returning returns right
role round rule rules run running runs same save saw say says score second section see seen select send sending
sends sent separate serve served server servers serves service set sets several shall she short should show
shows side simple simply since single skip skipped skips small so some something soon sort special specific
split stable stack start started starting starts state states step steps still stop stopped stops store stored
straight such sure system take taken takes taking talk task tasks tell tells term terms test tested testing tests
than that the their them themselves then there these they thing things think this those though thought three
through time times to today together too took top total toward tried try turn turned twice two type types under
understand unless until up upon us use used uses using usually value values very via wait waited waits want
wanted wants was way ways we well went were what when where whether which while who whole whom whose why will
with within without word words work worked working works would write writes writing written wrong wrote yes yet
you your yours zero
""".split())

# Names of grader internals that no participant sees in a statement or report.
INTERNAL = set("""
02x 04x adu cg_checks cg_checks_l2 check_smoke cg_plan labkit json yaml validator instrument stop_after
facts findings verdict verdicts py bn
""".split())

# Verbs of a sentence or table row: a backticked term there is defined by the sentence around it.
VERBS = set("""
is are was were be been being am has have had do does did can could may might must will would shall should
accept accepts accepted add adds added answer answers answered appear appears appeared arrive arrives arrived
ask asks asked build builds built call calls called carry carries carried check checks checked close closes closed
come comes came complete completes completed connect connects connected contain contains contained copy copies
copied cover covers covered create creates created differ differs differed draw draws drew drop drops dropped end
ends ended fail fails failed finish finishes finished flow flows flowed follow follows followed forward forwards
forwarded get gets got give gives gave go goes went happen happens happened has have had hear hears heard hold
holds held include includes included keep keeps kept know knows knew leave leaves left let lets look looks looked
make makes made match matches matched mean means meant measure measures measured meet meets met move moves moved
need needs needed open opens opened order orders ordered parse parses parsed pass passes passed poll polls polled
print prints printed reach reaches reached read reads receiving receive receives received record records recorded
remain remains remained remove removes removed repeat repeats repeated replace replaces replaced reply replies
replied report reports reported request requests requested require requires required return returns returned run
runs ran say says says see sees saw seen send sends sent serve serves served set sets set show shows showed skip
skips skipped stall stalls stalled start starts started stop stops stopped take takes took tell tells told test tests
tested think thinks thought turn turns turned use uses used use wait waits waited want wants wanted work works
worked write writes wrote
""".split())


def sections(text: str) -> dict[int, str]:
    parts = re.split(r"^## (\d+)\. .*$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-zA-Z0-9_]+", text.lower())
            if t and not t.isdigit() and len(t) > 1}


def glossary_entries(text: str) -> list[tuple[str, str]]:
    section = sections(text)[6]
    entries = []
    for line in section.splitlines():
        m = re.fullmatch(r"- \*\*([^*]+)\*\*:\s*(.+)", line.strip())
        if m:
            entries.append((m[1], m[2]))
    return entries


@pytest.mark.parametrize("level", [1, 2])
def test_every_section_reference_resolves_to_a_heading(level):
    text = STATEMENTS[level].read_text()
    found = sections(text)
    assert len(found) >= 6
    refs = [int(n) for n in re.findall(r"[Ss]ection (\d+)", text)]
    assert all(n in found for n in refs), sorted(set(refs) - set(found))


def body_strings(path: Path, function_names: set[str]) -> list[str]:
    tree = ast.parse(path.read_text())
    out = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in function_names:
            body = node.body[1:] if node.body and isinstance(node.body[0], ast.Expr) \
                and isinstance(node.body[0].value, ast.Constant) else node.body
            for item in body:
                for inner in ast.walk(item):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        out.append(inner.value)
    return out


def terms(level: int) -> set[str]:
    """Every non-plain word of the check messages, check hints or host-suite case names of a level."""
    strings = body_strings(ROOT / "trusted" / "tools" / "cg_checks.py", {"judge", "_exc", "line_n"})
    if level == 2:
        strings += body_strings(ROOT / "trusted" / "tools" / "cg_checks_l2.py", {"judge_l2"})
    for ident, row in checks.TABLE.items():
        if not row[level]:
            continue
        strings.append(row[3])
        strings.append(checks.HINTS.get(ident, ""))
        strings.append(checks.EXPECTED_TEXT.get(ident, ""))
    words = set()
    for text in strings:
        words |= tokens(text)
    for case in suite.cases(random.Random(1)):
        words |= {t for t in re.split(r"[^a-z0-9]+", case.id.lower()) if t and not t.isdigit() and len(t) > 1}
    return {w for w in words if w not in PLAIN and w not in INTERNAL and not re.fullmatch(r"r\d+", w)}


def defined_terms(text: str) -> set[str]:
    """Glossary heads with a definition of at least 8 words, and backticked words in a sentence
    or table row of sections 1 to 5 that has a verb."""
    out = set()
    for head, definition in glossary_entries(text):
        if len(definition.split()) >= 8:
            out |= tokens(head)
    for number in range(1, 6):
        section = sections(text).get(number, "")
        block: list[str] = []
        fenced = False

        def take(block_lines: list[str]) -> None:
            nonlocal out
            if not block_lines:
                return
            if any(line.lstrip().startswith("|") for line in block_lines):
                sentences = [line for line in block_lines if line.lstrip().startswith("|")]
            else:
                sentences = re.split(r"(?<=[.!?])\s+", " ".join(line.strip() for line in block_lines))
            for sentence in sentences:
                words = {w.strip(".,;:`*()").lower() for w in sentence.split()}
                if not any(w in VERBS or w.rstrip("s") in VERBS or w.rstrip("ed") in VERBS
                           or w.rstrip("ing") in VERBS for w in words):
                    continue
                for span in re.findall(r"`([^`]+)`", sentence):
                    out |= tokens(span)

        for line in section.splitlines():
            if line.strip().startswith("```"):
                fenced = not fenced
                take(block)
                block = []
                continue
            if fenced:
                continue
            if not line.strip():
                take(block)
                block = []
            elif line.lstrip().startswith("|"):
                take(block)
                block = []
                take([line])
            else:
                block.append(line)
        take(block)
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_every_bold_token_in_the_glossary_is_an_entry_head_and_at_most_25(level):
    text = STATEMENTS[level].read_text()
    section = sections(text)[6]
    entries = glossary_entries(text)
    assert entries and len(entries) <= 25, (level, len(entries))
    heads = [head for head, _ in entries]
    assert len(set(heads)) == len(heads), (level, heads)
    for head, definition in entries:
        assert len(definition.split()) >= 8, (level, head)
        sentences = re.split(r"(?<=[.!?])\s+", definition.strip())
        assert 1 <= len(sentences) <= 2 and definition.strip().endswith("."), (level, head, len(sentences))
    entry_lines = {line.strip() for line in section.splitlines()
                   if re.fullmatch(r"- \*\*([^*]+)\*\*:\s*(.+)", line.strip())}
    for line in section.splitlines():
        for bold in re.findall(r"\*\*([^*]+)\*\*", line):
            assert line.strip().startswith(f"- **{bold}**:") and line.strip() in entry_lines, (level, line)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_defines_every_term_of_the_check_messages_and_host_suite(level):
    text = STATEMENTS[level].read_text()
    lowered = text.lower()
    for term in REQUIRED[level]:
        assert term.lower() in lowered, (level, term)
    defined = defined_terms(text)
    missing = sorted(term for term in terms(level) if term not in defined)
    assert not missing, (level, missing)


@pytest.mark.parametrize("level", [1, 2])
def test_the_rules_of_the_level_are_in_the_statement_with_their_check(level):
    text = STATEMENTS[level].read_text()
    wanted = range(1, 15) if level == 1 else range(15, 23)
    for number in wanted:
        line = next((row for row in text.splitlines() if re.match(rf"\| R{number} \|", row)), None)
        assert line, (level, number)
        owner = next(ident for ident, row in checks.TABLE.items() if f"R{number}" in row[4])
        assert f"`{owner}`" in line, (level, number, owner)
    if level == 2:
        assert all(f"R{n}" not in text for n in range(1, 15)) is False  # R1 to R14 are named as already working


COMMON_REQUIRED = [
    "MBAP", "transaction id", "protocol id", "unit id", "PDU", "CRC-16", "T3.5", "T1.5",
    "0xA001", "0xFFFF", "0x80", "1.75 ms", "860 us", "MB-SL", "RTU", "SCADA", "panel",
    "RS-485", "Ethernet", "split", "silent", "absent", "broken reply", "tests/run.sh",
    "entrypoint.sh", "report.html", "results.json", "build", "native-tests", "trusted-inputs",
    "run-completes", "two-clients", "mbap", "rtu-request", "bus-timing", "replies", "no-answer",
    "broken-reply", "own-answer",
]
REQUIRED = {
    1: COMMON_REQUIRED + ["0x0B", "0x04", "0x01", "0x02", "2.0 ms", "300 ms", "2.5 ms"],
    2: COMMON_REQUIRED + ["0x0B", "0x04", "0x0A", "0x06", "0x01", "0x02", "2.0 ms", "300 ms",
                         "2.5 ms", "late reply", "stall", "broadcast", "pipeline", "reserved",
                         "late-reply", "stalled-client", "reconnect", "queue", "bad-requests"],
}


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_does_not_give_check_tolerances_or_matrix_switches(level):
    text = STATEMENTS[level].read_text()
    for phrase in ("check accepts", "check allows", "CG_RUN_ANYWAY", "trusted "):
        assert phrase not in text, (level, phrase)


def test_level_1_statement_has_nothing_of_level_2_except_one_closing_sentence():
    lines = STATEMENTS[1].read_text().splitlines()
    level_2 = [line for line in lines if "level 2" in line.lower()]
    assert len(level_2) == 1 and level_2[0] in lines[-3:], level_2
    body = "\n".join(line for line in lines if line not in level_2)
    for word in ("0x0A", "0x06", "pipe4", "bcast_follow", "late_repeat", "late-reply",
                 "stalled-client", "reconnect", "queue", "bad-requests", "protocol id is skipped"):
        assert word not in body, word


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_has_one_story_and_no_typed_line_count(level):
    text = STATEMENTS[level].read_text()
    assert "Story in five" not in text and "story in five" not in text
    assert not re.search(r"\b\d+\s+to\s+\d+\s+typed lines|\btyped lines\b", text)


def test_the_worked_frame_and_its_bytes_are_in_both_statements():
    for level, path in STATEMENTS.items():
        text = path.read_text()
        assert "12 34 00 00 00 06 01" in text
        assert "84 0a" in text and "39 9b" in text
        assert "010300000001" in text
        assert "0xA001" in text and "0xFFFF" in text


@pytest.mark.parametrize("level", [1, 2])
def test_every_todo_of_a_starter_is_in_its_statement_and_the_other_way_round(level):
    starter_numbers = set()
    for path in sorted((STARTERS[level] / "src").glob("*.[ch]")):
        starter_numbers |= {int(n) for n in re.findall(r"\bTODO (\d+)\b", path.read_text())}
    statement_numbers = {int(n) for n in re.findall(r"\bTODO (\d+)\b", STATEMENTS[level].read_text())}
    assert starter_numbers, level
    assert starter_numbers == statement_numbers, (level, sorted(starter_numbers ^ statement_numbers))
    if level == 1:
        assert starter_numbers == set(range(1, 12))
    else:
        assert starter_numbers == set(range(12, 17))


def image_files(level: int) -> dict[str, Path]:
    """Paths under /workspace after the Dockerfile's COPY lines and RUN moves, mapped to the tree."""
    files: dict[str, Path] = {}
    for line in (ROOT / "docker" / "Dockerfile").read_text().splitlines():
        if not line.startswith("COPY "):
            continue
        parts = line.split()[1:]
        source, dest = parts[-2].replace("${LAB_LEVEL}", str(level)), parts[-1]
        root = ROOT / source
        if source.endswith("/"):
            for path in root.rglob("*"):
                if path.is_file():
                    files[(dest + path.relative_to(root).as_posix()).lstrip("/")] = path
        else:
            files[(dest + root.name if dest.endswith("/") else dest).lstrip("/")] = root
    # RUN: the level's own firmware and problem replace the seeds, then firmware_seed is copied to firmware
    if any(key.startswith("harness/level/firmware/") for key in files):
        files = {k: v for k, v in files.items() if not k.startswith("firmware_seed/") and not k.startswith("firmware/")}
        for key in [k for k in files if k.startswith("harness/level/firmware/")]:
            files["firmware_seed/" + key[len("harness/level/firmware/"):]] = files.pop(key)
    if any(key.startswith("harness/level/problem/") for key in files):
        files = {k: v for k, v in files.items() if not k.startswith("problem_seed/")}
        for key in [k for k in files if k.startswith("harness/level/problem/")]:
            files["problem_seed/" + key[len("harness/level/problem/"):]] = files.pop(key)
    for key in [k for k in files if k.startswith("firmware_seed/")]:
        files["firmware/" + key[len("firmware_seed/"):]] = files[key]
    return files


@pytest.mark.parametrize("level", [1, 2])
def test_every_promised_command_and_file_exists_in_the_image(level):
    files = image_files(level)
    for wanted in ("scripts/entrypoint.sh", "firmware/tests/run.sh", "firmware/tests/test_samples.c",
                   "firmware/src/mbap.c", "firmware/src/rtu.c", "firmware/src/gateway.c",
                   "firmware/src/rtu_rx.h", "problem_seed/problem.md", "renode/README.md"):
        assert wanted in files, (level, wanted)
    assert files["problem_seed/problem.md"] == STATEMENTS[level]
    text = STATEMENTS[level].read_text()
    assert "bash /workspace/firmware/tests/run.sh" in text
    assert "bash /workspace/scripts/entrypoint.sh" in text
    assert "/workspace/output/results.json" in text and "/workspace/output/report.html" in text
    for token in re.findall(r"`(/workspace/[\w./-]+)`", text):
        rel = token[len("/workspace/"):]
        if rel.startswith("output/"):
            continue
        assert rel in files, (level, token)
    dockerfile = (ROOT / "docker" / "Dockerfile").read_text()
    assert re.search(r"apt-get install .*\bgcc\b", dockerfile)
    assert (ROOT / files["firmware/tests/run.sh"]).is_file()
    assert "gcc " in (ROOT / files["firmware/tests/run.sh"]).read_text()