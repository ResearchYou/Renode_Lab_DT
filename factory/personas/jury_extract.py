"""Mechanical part of the statement jury: read a surface and list what can be asked about it.

Reads only what a participant sees before writing code: the statement (``problem/*.md``) and
the headers (``firmware/**/*.h``). No model, no judgement: every number with a unit, every
sentence that states a limit or an obligation, every identifier, each with file and line.
"""

from __future__ import annotations

import bisect
import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

UNITS = (
    "virtual seconds", "virtual second", "plant minutes", "plant minute", "milliseconds", "seconds",
    "second", "minutes", "minute", "samples", "sample", "superframes", "superframe", "telegrams",
    "characters", "character times", "bytes", "byte", "bits", "baud", "mm/s^2", "mm/s", "m/s^2", "m/s",
    "mg/L", "mL/h", "L/min", "ug", "mg", "km", "mm", "ms", "us", "ns", "NTU", "ppm", "kHz", "MHz", "Hz",
    "dBm", "mAh", "mA", "mV", "kV", "degC", "rpm", "ml", "min", "%", "s", "m", "g", "h", "V", "A", "L", "N",
)
UNIT_RE = "|".join(re.escape(unit) for unit in sorted(UNITS, key=len, reverse=True))
NUMBER = r"\d[\d,]*(?:\.\d+)?"
NUMBER_RE = re.compile(rf"(?<![\w.])({NUMBER}(?:\s?(?:\.\.\.?|-|to)\s?{NUMBER})?)\s?({UNIT_RE})(?!\w)")
# Constants carry their unit in the name: PG_WATCHDOG_MS 30u.
DEFINE_RE = re.compile(r"^\s*#\s*define\s+(\w+)\s+\(?(\d+(?:\.\d+)?)[uUlLfF]*\)?(?!\w)")
SUFFIX_UNITS = {
    "MS": "ms", "US": "us", "MM": "mm", "PCT": "%", "ML_H": "mL/h", "HZ": "Hz", "SAMPLES": "samples",
    "RMS_MG": "mg", "LEN": "bytes", "BYTES": "bytes", "SECONDS": "s",
}
RULE_WORDS = (
    "must", "shall", "at most", "at least", "within", "no more than", "no later than", "longer than",
    "never", "only after", "only when", "only on", "until", "exactly", "under", "above", "below", "do not",
)
RULE_RE = re.compile(r"\b(" + "|".join(RULE_WORDS) + r")\b", re.IGNORECASE)
SENTENCE_END_RE = re.compile(r"(?<=[.!?;])\s+(?=[^\s])|\s*\|\s*")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
SPAN_RE = re.compile(r"`([^`]+)`")
WORD_RE = re.compile(r"[A-Za-z_]\w*")
CAPS_RE = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b")
COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
C_WORDS = frozenset(
    "auto bool break case char const continue default define defined do double else endif enum extern false "
    "float for goto if ifdef ifndef include inline int int16_t int32_t int64_t int8_t long null return short "
    "signed size_t sizeof static stdbool stddef stdint struct switch true typedef uint16_t uint32_t uint64_t "
    "uint8_t union unsigned void volatile while NULL UINT64_MAX h".split()
)


@dataclass(frozen=True)
class Document:
    """One text of the surface; ``path`` is relative to the surface directory."""

    path: str
    text: str

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines()

    @property
    def is_header(self) -> bool:
        return self.path.endswith(".h")


@dataclass(frozen=True)
class Block:
    """Lines that read as one text (a paragraph, a list item, a table row, a comment)."""

    text: str
    starts: tuple[int, ...]  # offset of each source line in ``text``
    lines: tuple[int, ...]   # its 1-based line number

    def line_at(self, offset: int) -> int:
        return self.lines[max(0, bisect.bisect_right(self.starts, offset) - 1)]


def load_surface(surface: Path) -> list[Document]:
    """The statement, then the headers; a surface without a statement is an error."""
    statements = sorted((surface / "problem").rglob("*.md"))
    if not statements:
        raise FileNotFoundError(f"{surface / 'problem'}: no statement (*.md)")
    headers = sorted((surface / "firmware").rglob("*.h"))
    return [Document(str(path.relative_to(surface)), path.read_text(encoding="utf-8"))
            for path in statements + headers]


def make_block(parts: list[tuple[int, str]]) -> Block:
    text, starts, lines = "", [], []
    for number, line in parts:
        if text:
            text += " "
        starts.append(len(text))
        lines.append(number)
        text += line.strip()
    return Block(text, tuple(starts), tuple(lines))


def markdown_blocks(document: Document) -> Iterator[Block]:
    """Paragraphs, list items, table rows and headings; code fences are left out."""
    parts: list[tuple[int, str]] = []
    fenced = False
    for number, line in enumerate(document.lines, 1):
        stripped = line.strip()
        fence = stripped.startswith("```")
        alone = stripped.startswith(("|", "#"))
        if parts and (fence or fenced or alone or not stripped or LIST_ITEM_RE.match(line)):
            yield make_block(parts)
            parts = []
        if fence:
            fenced = not fenced
        elif alone and not fenced:
            yield make_block([(number, line)])
        elif stripped and not fenced:
            parts.append((number, line))
    if parts:
        yield make_block(parts)


def comment_blocks(document: Document) -> Iterator[Block]:
    """Each paragraph of each C comment."""
    for match in COMMENT_RE.finditer(document.text):
        first = document.text.count("\n", 0, match.start()) + 1
        parts: list[tuple[int, str]] = []
        for number, line in enumerate(match.group().splitlines(), first):
            clean = re.sub(r"^\s*(?:/\*+|\*+/|//+|\*)?", "", line)
            clean = re.sub(r"\*+/\s*$", "", clean).strip()
            if clean:
                parts.append((number, clean))
            elif parts:
                yield make_block(parts)
                parts = []
        if parts:
            yield make_block(parts)


def blocks(document: Document) -> list[Block]:
    return list(comment_blocks(document) if document.is_header else markdown_blocks(document))


def sentences(block: Block) -> Iterator[tuple[int, str]]:
    """(line, sentence) pairs; table cells count as sentences."""
    start = 0
    ends = [(match.start(), match.end()) for match in SENTENCE_END_RE.finditer(block.text)]
    for end, following in [*ends, (len(block.text), len(block.text))]:
        sentence = block.text[start:end].strip()
        if sentence:
            yield block.line_at(start), sentence
        start = following


def constant_unit(name: str) -> str | None:
    for suffix, unit in sorted(SUFFIX_UNITS.items(), key=lambda item: -len(item[0])):
        if name.endswith("_" + suffix):
            return unit
    return None


def extract_numbers(documents: list[Document]) -> list[dict[str, Any]]:
    """Every number with a unit, one entry per value and unit with all its places."""
    found: dict[tuple[str, str], list[str]] = {}

    def add(value: str, unit: str, where: str) -> None:
        places = found.setdefault((re.sub(r"\s", "", value), unit), [])
        if where not in places:
            places.append(where)

    for document in documents:
        for block in blocks(document):
            for match in NUMBER_RE.finditer(block.text):
                add(match.group(1), match.group(2), f"{document.path}:{block.line_at(match.start())}")
        if document.is_header:
            for number, line in enumerate(document.lines, 1):
                match = DEFINE_RE.match(line)
                unit = constant_unit(match.group(1)) if match else None
                if match and unit:
                    add(match.group(2), unit, f"{document.path}:{number} {match.group(1)}")
    return [{"value": value, "unit": unit, "where": where} for (value, unit), where in found.items()]


def extract_rules(documents: list[Document]) -> list[dict[str, Any]]:
    """Every sentence that states an obligation or a limit."""
    rules = []
    for document in documents:
        for block in blocks(document):
            for line, sentence in sentences(block):
                words = list(dict.fromkeys(word.lower() for word in RULE_RE.findall(sentence)))
                if words:
                    rules.append({"where": f"{document.path}:{line}", "words": words, "text": sentence})
    return rules


def statement_identifiers(line: str) -> set[str]:
    """Code names in one line of the statement: in backticks, or CAPS_WITH_UNDERSCORES."""
    names = set(CAPS_RE.findall(line))
    for span in SPAN_RE.findall(line):
        if "/" in span or re.search(r"\.(?:c|h|md|txt|log|json|html|sh|py|conf|overlay)\b", span):
            continue  # a path
        whole = span.rstrip("()")
        names.update(word for word in WORD_RE.findall(span) if "_" in word or word == whole)
    return names - C_WORDS


def extract_identifiers(documents: list[Document]) -> list[dict[str, Any]]:
    """Every code name with the lines that use it; an empty list says one side never names it."""
    uses: dict[str, dict[str, list[str]]] = {}
    for document in documents:
        side = "headers" if document.is_header else "statement"
        # Blank the comments but keep the line numbers.
        text = (COMMENT_RE.sub(lambda match: re.sub(r"[^\n]", " ", match.group()), document.text)
                if document.is_header else document.text)
        for number, line in enumerate(text.splitlines(), 1):
            names = ({word for word in WORD_RE.findall(line) if len(word) > 2} - C_WORDS
                     if document.is_header else statement_identifiers(line))
            for name in names:
                uses.setdefault(name, {"statement": [], "headers": []})[side].append(f"{document.path}:{number}")
    return [{"name": name, **uses[name]} for name in sorted(uses)]


def extract(documents: list[Document]) -> dict[str, Any]:
    return {
        "numbers": extract_numbers(documents),
        "rules": extract_rules(documents),
        "identifiers": extract_identifiers(documents),
    }


def digests(documents: list[Document]) -> list[dict[str, str]]:
    return [{"path": document.path, "sha256": hashlib.sha256(document.text.encode()).hexdigest()}
            for document in documents]


def plain(text: str) -> str:
    """Text without markup, case and spacing, for finding a quotation."""
    return re.sub(r"[\s`*|\\]+", " ", text).strip().lower()


def locate(documents: list[Document], quote: str) -> str | None:
    """``path:line`` where a quotation begins, or None when the surface does not contain it."""
    wanted = plain(quote).strip(" .\"'")
    if not wanted:
        return None
    for document in documents:
        parts: list[str] = []
        starts: list[int] = []
        numbers: list[int] = []
        length = 0
        for number, line in enumerate(document.lines, 1):
            clean = plain(re.sub(r"^\s*(?:/\*+|\*+/|\*)", "", line) if document.is_header else line)
            if clean:
                starts.append(length)
                numbers.append(number)
                parts.append(clean)
                length += len(clean) + 1
        found = " ".join(parts).find(wanted)
        if found >= 0:
            return f"{document.path}:{numbers[bisect.bisect_right(starts, found) - 1]}"
    return None
