#!/usr/bin/env python3
"""Statement jury: persona readers answer closed questions; where they split, the text is ambiguous.

    jury.py extract --surface S --scenario NAME --out questions.json   numbers, rules, names (no model)
    jury.py draft   --surface S --questions questions.json --out D     one model call writes questions
    jury.py check   --surface S --questions questions.json             are the questions well formed
    jury.py prompt  --surface S --questions questions.json --persona P the text one juror gets
    jury.py ask     --surface S --questions questions.json --out D     one launcher call per juror, then tally
    jury.py tally   --surface S --questions questions.json --out D     count saved answers again

`ask` and `draft` call the persona launcher (a model); everything else is local. Exit codes: 0 done,
2 bad input, 3 void (too few jurors answered: no verdict). JURY.md explains the method.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import jury_extract
import session

SCHEMA_QUESTIONS = "jury.questions/1"
SCHEMA_RESULT = "jury.result/1"
SCHEMA_KEY = "jury.key/1"
SCHEMA_PROVIDERS = "jury.providers/1"
LIBRARY = session.HERE / "library"
DEFAULT_JURORS = "ana-georgescu,andrei-ionescu,cristian-neagu,darius-stan,ioana-popescu,sofia-martins"
UNCLEAR = "unclear"
QUORUM = 4
JUROR_TIMEOUT = 3600
# run-block.sh passes the message as one argument; Linux allows 128 KiB for one.
MAX_MESSAGE_BYTES = 128 * 1024 - 1
TEMPLATES = {
    "deadline": "After <event>, how long until <reaction> at the latest? (number, unit given)",
    "duration": "How long does <state or action> last? (number, unit given)",
    "value": "What is the value of <quantity> in <situation>? (number, unit given)",
    "boundary": "<quantity> is exactly <limit>: accepted or rejected?",
    "sequence": "Which of these sequences is allowed (or required)?",
    "term": "What does the term <T> mean here? (pick one)",
    "rule": "In <situation>, what must the firmware do? (pick one)",
}
QUESTION_ID_RE = re.compile(r"^[a-z]{2,4}-\d{2}$")
OPTION_IDS = "ABCDEF"
NUMBER_ANSWER_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*(.*)$")
# Of a persona file, what says how they read; pace, budget and feedback belong to a lab session.
READER_FIELDS = ("name", "age", "role", "situation", "knows", "does_not_know", "languages", "personality", "habits")
PROVIDER_FIELDS = {"id", "name", "model", "endpoint", "key_env"}
PROVIDER_ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
KEY_ENV_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
ENDPOINT_RE = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._/-]*)?$")
EVERY_TOOL = (
    "*", "read", "edit", "write", "patch", "glob", "grep", "list", "lsp", "bash", "shell", "todowrite", "todoread",
    "question", "plan_enter", "plan_exit", "doom_loop", *session.DENIED_TOOLS,
)


class JuryError(ValueError):
    """Bad input: the message says which file or question."""


# ---- questions ---------------------------------------------------------------------------


def dump(path: Path, value: Any) -> None:
    session.write_atomic(path, json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def load_json(path: Path, schema: str) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise JuryError(f"{path}: not JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != schema:
        raise JuryError(f"{path}: schema must be {schema}")
    return doc


def question_problems(question: Any, documents: list[jury_extract.Document] | None) -> list[str]:
    """What is wrong with one question; ``documents`` also checks its quotations."""
    if not isinstance(question, dict):
        return ["a question must be an object"]
    name = question.get("id")
    if not isinstance(name, str) or not QUESTION_ID_RE.match(name):
        return [f"id {name!r} must look like pg-01"]
    problems = []
    if question.get("template") not in TEMPLATES:
        problems.append(f"template must be one of {', '.join(TEMPLATES)}")
    for field in ("text", "tests"):
        if not isinstance(question.get(field), str) or not question[field].strip():
            problems.append(f"{field} must be a sentence")
    options, unit = question.get("options"), question.get("unit")
    if (options is None) == (unit is None):
        problems.append("give either options (a choice) or unit (a number)")
    elif options is not None:
        if not isinstance(options, dict) or list(options) != list(OPTION_IDS[:len(options)]) or len(options) < 2:
            problems.append("options must be A, B, ... (two to six)")
        elif not all(isinstance(text, str) and text.strip() for text in options.values()):
            problems.append("every option needs a text")
        elif len({text.strip().lower() for text in options.values()}) != len(options):
            problems.append("two options say the same")
    elif not isinstance(unit, str) or not unit.strip():
        problems.append("unit must be a text such as ms")
    refs = question.get("refs")
    if not isinstance(refs, list) or not refs:
        problems.append("refs must list the lines the question tests")
    else:
        for ref in refs:
            if not (isinstance(ref, dict) and isinstance(ref.get("where"), str) and isinstance(ref.get("quote"), str)):
                problems.append("a ref needs where (path:line) and quote")
            elif documents is not None:
                problems.extend(ref_problems(ref, documents))
    if "cannot_tell" in question and not (isinstance(question["cannot_tell"], str) and question["cannot_tell"].strip()):
        problems.append("cannot_tell must say why the statement does not decide it")
    return [f"{name}: {problem}" for problem in problems]


def ref_problems(ref: dict[str, str], documents: list[jury_extract.Document]) -> list[str]:
    path, _, line = ref["where"].rpartition(":")
    document = next((doc for doc in documents if doc.path == path), None)
    if document is None or not line.isdigit() or not 1 <= int(line) <= len(document.lines):
        return [f"{ref['where']} is not a line of the surface"]
    # A quotation may run over wrapped lines, so look from the named line on.
    tail = jury_extract.Document(path, "\n".join(document.lines[int(line) - 1:]))
    if jury_extract.locate([tail], ref["quote"]) != f"{path}:1":
        return [f"{ref['where']} does not contain {ref['quote']!r}"]
    return []


def check_questions(doc: dict[str, Any], documents: list[jury_extract.Document] | None = None) -> None:
    questions = doc.get("questions")
    if not isinstance(questions, list):
        raise JuryError("questions must be a list")
    problems = [problem for question in questions for problem in question_problems(question, documents)]
    ids = Counter(question["id"] for question in questions if isinstance(question, dict) and "id" in question)
    problems += [f"{name}: used {count} times" for name, count in ids.items() if count > 1]
    if documents is not None and doc.get("source") != jury_extract.digests(documents):
        problems.append("the surface is not the one the questions were extracted from (sha256 differ); "
                        "run extract again and check the questions")
    if problems:
        raise JuryError("bad question file:\n- " + "\n- ".join(problems))


def questions_digest(doc: dict[str, Any]) -> str:
    """Digest of what the jurors are asked; the author's notes and references may change later."""
    asked = [{field: question.get(field) for field in ("id", "text", "options", "unit")}
             for question in doc["questions"]]
    return hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()


def load_questions(path: Path, documents: list[jury_extract.Document]) -> dict[str, Any]:
    doc = load_json(path, SCHEMA_QUESTIONS)
    check_questions(doc, documents)
    if not doc["questions"]:
        raise JuryError(f"{path}: no questions yet; write them or run draft")
    return doc


def load_key(path: Path | None, doc: dict[str, Any]) -> dict[str, str]:
    """The scenario owner's answers as normalised answers; never shown to a juror."""
    if path is None:
        return {}
    key = load_json(path, SCHEMA_KEY)
    if key.get("scenario") != doc["scenario"]:
        raise JuryError(f"{path}: the key is for {key.get('scenario')!r}, the questions for {doc['scenario']!r}")
    questions = {question["id"]: question for question in doc["questions"]}
    answers = {}
    for name, value in (key.get("answers") or {}).items():
        if name not in questions:
            raise JuryError(f"{path}: {name} is not a question")
        answer = normalise(questions[name], value)
        if answer is None or answer == UNCLEAR:
            raise JuryError(f"{path}: {name}: {value!r} is not an answer to this question")
        answers[name] = answer
    return answers


# ---- who answers -------------------------------------------------------------------------


def load_providers(path: Path | None) -> dict[str, dict[str, str]]:
    """Model providers besides the base config's, by id. The file names the variable that holds a key,
    never the key: an unknown field is refused, so a pasted key does not go unnoticed."""
    if path is None:
        return {}
    providers = {}
    for entry in load_json(path, SCHEMA_PROVIDERS).get("providers") or []:
        if not isinstance(entry, dict) or not all(isinstance(value, str) for value in entry.values()):
            raise JuryError(f"{path}: a provider must be an object of texts")
        name = entry.get("id", "")
        extra = sorted(set(entry) - PROVIDER_FIELDS)
        if extra:
            raise JuryError(f"{path}: provider {name!r}: unknown fields {', '.join(extra)} (a key is never stored: name "
                            "its environment variable in key_env)")
        if not PROVIDER_ID_RE.match(name) or name in providers:
            raise JuryError(f"{path}: provider id {name!r} must be a new lowercase word")
        if not entry.get("model") or not ENDPOINT_RE.match(entry.get("endpoint", "")):
            raise JuryError(f"{path}: provider {name!r} needs a model and an http(s) endpoint without credentials")
        if not KEY_ENV_RE.match(entry.get("key_env", "")):
            raise JuryError(f"{path}: provider {name!r}: key_env must be the NAME of an environment variable")
        providers[name] = entry
    if not providers:
        raise JuryError(f"{path}: no providers")
    return providers


def parse_jurors(text: str, providers: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """``persona`` or ``persona@provider``, comma separated. The same persona may sit once per provider."""
    jurors = []
    for spec in text.split(","):
        name, at, provider = spec.strip().partition("@")
        if at and provider not in providers:
            raise JuryError(f"juror {spec!r}: no provider {provider!r}; --providers names "
                            f"{', '.join(providers) or 'none'}")
        persona = session.load_persona(persona_path(name))
        jurors.append({"id": f"{persona['id']}@{provider}" if at else persona["id"], "persona": persona,
                       "provider": providers.get(provider)})
    if len({juror["id"] for juror in jurors}) != len(jurors):
        raise JuryError("a juror is named twice")
    return jurors


def use_provider(config: dict[str, Any], provider: dict[str, str], effort: str) -> None:
    """Replace every provider and model of the config: nothing of this juror reaches another endpoint."""
    config.pop("providers", None)
    config["provider"] = {provider["id"]: {
        "name": provider.get("name") or provider["id"], "npm": "@ai-sdk/openai-compatible",
        "options": {"baseURL": provider["endpoint"], "apiKey": f"{{env:{provider['key_env']}}}"},
        "models": {provider["model"]: {"name": provider["model"], "options": {"reasoningEffort": effort}}},
    }}
    config["model"] = config["small_model"] = f"{provider['id']}/{provider['model']}"


# ---- what a juror sees -------------------------------------------------------------------


def presented(question: dict[str, Any], persona_id: str) -> list[tuple[str, str]]:
    """(shown letter, real option id): the order differs per juror, so a habit of answering A cancels."""
    order = list(question["options"])
    random.Random(f"{persona_id}/{question['id']}").shuffle(order)
    return list(zip(OPTION_IDS, order))


def question_order(questions: list[dict[str, Any]], persona_id: str) -> list[dict[str, Any]]:
    order = list(questions)
    random.Random(persona_id).shuffle(order)
    return order


def render_question(question: dict[str, Any], persona_id: str) -> str:
    lines = [f"### {question['id']}", question["text"]]
    if question.get("options"):
        lines += [f"{shown}) {question['options'][real]}" for shown, real in presented(question, persona_id)]
    else:
        lines.append(f"Answer with a number in {question['unit']}.")
    return "\n".join(lines)


def render_surface(documents: list[jury_extract.Document]) -> str:
    parts = []
    for document in documents:
        parts.append(f"===== FILE {document.path} =====")
        parts += [f"{number}| {line}" for number, line in enumerate(document.lines, 1)]
        parts.append(f"===== END {document.path} =====\n")
    return "\n".join(parts)


def render_reader(persona: dict[str, Any]) -> str:
    """The juror's character, as the session harness renders it, and the rules of the jury."""
    lines = ["# Your character", ""]
    for field in READER_FIELDS:
        if field in persona:
            value = persona[field]
            lines.append(f"## {field}")
            lines += session.render_value(value, 1) if isinstance(value, (dict, list)) else [str(value)]
            lines.append("")
    lines += [
        "# This task", "",
        "You have just been given a lab assignment and read it before writing any code. You answer questions",
        "about what it asks, as this character understands it. You write no code and use no tools: everything",
        "there is to read is in the message.", "",
    ]
    return "\n".join(lines)


def render_prompt(documents: list[jury_extract.Document], questions: list[dict[str, Any]], persona_id: str) -> str:
    asked = "\n\n".join(render_question(question, persona_id) for question in question_order(questions, persona_id))
    return f"""Below are the statement of a lab assignment and the headers it comes with. Line numbers are added.
Read all of it, then answer every question from this text alone.

{render_surface(documents)}
# Questions

{asked}

# How to answer

- Answer what the text says, not what you would design. If two places disagree, give the answer you would
  program and quote the place you followed.
- If the text does not decide the question, answer "{UNCLEAR}". Do not use it for a question that is only hard.
- confidence: 1 (a guess) to 5 (the text says it outright).
- quote: the one sentence or table cell you relied on, copied exactly, without the line number. For
  "{UNCLEAR}", the sentence that should have decided it.

Reply with one JSON object and nothing else, one entry per question ({len(questions)} in all):

{{"answers": [{{"id": "<question id>", "answer": "<letter, number or {UNCLEAR}>", "confidence": 3, "quote": "<text>"}}]}}
"""


def reader_config(base: Path, brief: Path, effort: str, provider: dict[str, str] | None = None) -> dict[str, Any]:
    """The session's locked-down config with every tool denied and only the reader's brief as instructions."""
    config = session.build_config(base, brief, effort)
    config["instructions"] = [str(brief)]
    config["permission"] = dict.fromkeys(EVERY_TOOL, "deny")
    if provider:
        use_provider(config, provider, effort)
    return config


# ---- one launcher call -------------------------------------------------------------------


def refuse_repository(path: Path) -> None:
    """opencode widens a project to the repository around it, so jurors live outside every one."""
    for parent in [path, *path.parents]:
        if (parent / ".git").exists():
            raise JuryError(f"{path} is inside the git repository {parent}; choose a directory outside")


def call_launcher(directory: Path, name: str, message: str, brief: str, effort: str,
                  args: argparse.Namespace, provider: dict[str, str] | None = None) -> dict[str, Any]:
    """One block through the persona launcher, in a session layout with an empty workspace."""
    size = len(message.encode())
    if size > MAX_MESSAGE_BYTES:
        raise JuryError(f"the prompt is {size} bytes; the launcher takes at most {MAX_MESSAGE_BYTES} "
                        "(ask fewer questions or shorten the surface)")
    workspace, private = directory / "workspace", directory / "private"
    block = private / "blocks" / "b01"
    for folder in (workspace, private / "bin", private / "config" / "opencode", block):
        folder.mkdir(parents=True, exist_ok=True)
    (private / "brief.md").write_text(brief, encoding="utf-8")
    dump(private / "config" / "opencode" / "opencode.json",
         reader_config(Path(args.base_config), (private / "brief.md").resolve(), effort, provider))
    message_file = block / "message.md"
    message_file.write_text(message, encoding="utf-8")
    runs_dir = Path(args.runs_dir).resolve()
    runs_dir.mkdir(parents=True, exist_ok=True)
    env = session.launcher_env({"private": str(private.resolve()), "workspace": str(workspace.resolve())})
    env["PERSONA_RUNS_DIR"] = str(runs_dir)
    if provider and provider["key_env"] != "FEP_OWNER_TOKEN":
        # run-block.sh reads the owner token when this is empty; another provider's juror never needs it.
        env["FEP_OWNER_TOKEN"] = "not-used-by-this-juror"
    started = time.monotonic()
    try:
        exit_code = subprocess.run([str(Path(args.launcher).resolve()), name, str(message_file.resolve())],
                                   capture_output=True, timeout=args.timeout, env=env).returncode
    except subprocess.TimeoutExpired:
        exit_code = 124
    events = session.copy_launcher_output(name, runs_dir, block)
    _, tokens, last_text = session.parse_events(events)
    return {"exit": exit_code, "text": last_text, "tokens": tokens,
            "wall_seconds": round(time.monotonic() - started, 1),
            "edited": sorted(str(path.relative_to(workspace)) for path in workspace.rglob("*"))}


def find_object(text: str, field: str) -> dict[str, Any] | None:
    """The last JSON object in ``text`` that has ``field`` as a list; prose and fences around it are ignored."""
    decoder, found, position = json.JSONDecoder(), None, 0
    while (position := text.find("{", position)) >= 0:
        try:
            value, end = decoder.raw_decode(text, position)
        except json.JSONDecodeError:
            position += 1
            continue
        if isinstance(value, dict) and isinstance(value.get(field), list):
            found = value
        position = end
    return found


# ---- answers and verdicts ----------------------------------------------------------------


def normalise(question: dict[str, Any], value: Any) -> str | None:
    """An option id, a number as text or "unclear"; None when it answers nothing."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    text = str(value).strip()
    if text.lower() == UNCLEAR:
        return UNCLEAR
    if question.get("options"):
        letter = text.rstrip(").").upper()
        return letter if letter in question["options"] else None
    match = NUMBER_ANSWER_RE.match(text.replace(",", ""))
    if not match or match.group(2).strip() not in ("", question["unit"]):
        return None
    return f"{float(match.group(1)):.10g}"


def read_answers(reply: str, questions: list[dict[str, Any]], persona_id: str,
                 documents: list[jury_extract.Document]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """The usable answers of one reply, with shown letters turned back into option ids, and the problems."""
    doc = find_object(reply, "answers")
    if doc is None:
        return {}, ["no JSON object with answers in the reply"]
    by_id = {question["id"]: question for question in questions}
    answers: dict[str, dict[str, Any]] = {}
    problems = []
    for entry in doc["answers"]:
        name = entry.get("id") if isinstance(entry, dict) else None
        if not isinstance(name, str) or name not in by_id or name in answers:
            problems.append(f"entry for {name!r}: unknown or repeated question")
            continue
        answer = normalise(by_id[name], entry.get("answer"))
        confidence = entry.get("confidence")
        if answer is None:
            problems.append(f"{name}: {entry.get('answer')!r} is not an answer")
            continue
        if isinstance(confidence, bool) or not isinstance(confidence, int) or not 1 <= confidence <= 5:
            problems.append(f"{name}: confidence {confidence!r} is not 1 to 5")
            continue
        if by_id[name].get("options") and answer != UNCLEAR:
            answer = dict(presented(by_id[name], persona_id))[answer]
        quote = entry.get("quote") if isinstance(entry.get("quote"), str) else ""
        answers[name] = {"answer": answer, "confidence": confidence, "quote": quote.strip(),
                         "where": jury_extract.locate(documents, quote)}
    problems += [f"{name}: not answered" for name in by_id if name not in answers
                 and not any(problem.startswith(f"{name}:") for problem in problems)]
    return answers, problems


def answer_text(question: dict[str, Any], answer: str) -> str:
    if answer == UNCLEAR:
        return "the text does not decide it"
    if question.get("options"):
        return question["options"][answer]
    return f"{answer} {question['unit']}"


def judge(question: dict[str, Any], jurors: list[dict[str, Any]], key: str | None, quorum: int) -> dict[str, Any]:
    """The verdict on one question from the jurors who answered it."""
    votes = [(juror["id"], juror["answers"][question["id"]]) for juror in jurors
             if question["id"] in juror["answers"]]
    counts = Counter(vote["answer"] for _, vote in votes)
    definite = [(answer, count) for answer, count in counts.items() if answer != UNCLEAR]
    top = max((count for _, count in definite), default=0)
    modal = sorted(answer for answer, count in definite if count == top)
    verdict: dict[str, Any] = {
        "id": question["id"], "template": question["template"], "text": question["text"],
        "tests": question["tests"], "refs": question["refs"], "votes": len(votes),
        "modal": modal, "modal_text": [answer_text(question, answer) for answer in modal],
        # "unclear" never counts as agreement: six readers who cannot tell are a finding.
        "agreement": round(top / len(votes), 3) if votes else None,
        "unclear": counts[UNCLEAR],
        "mean_confidence": round(sum(vote["confidence"] for _, vote in votes) / len(votes), 2) if votes else None,
        "answers": [
            {"answer": answer, "text": answer_text(question, answer), "count": count,
             "jurors": [{"id": name, **{field: vote[field] for field in ("confidence", "quote", "where")}}
                        for name, vote in votes if vote["answer"] == answer]}
            for answer, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ],
    }
    if "cannot_tell" in question:
        verdict["cannot_tell"] = question["cannot_tell"]
    against = len(votes) - top
    if len(votes) < quorum:
        verdict["status"] = "not judged"
    elif against == 0:
        verdict["status"] = "agreed"
    else:
        verdict["status"] = "one dissent" if against == 1 else "split"
    if key is not None:
        verdict["key"] = key
        verdict["key_text"] = answer_text(question, key)
        verdict["key_agreement"] = round(counts[key] / len(votes), 3) if votes else None
        verdict["misleads"] = len(votes) >= quorum and bool(modal) and key not in modal
    return verdict


def rank(verdict: dict[str, Any]) -> tuple[Any, ...]:
    """Most disagreement first; of equals the more confident jury, whose readers would not have asked."""
    judged = verdict["status"] != "not judged"
    return (not judged, verdict["agreement"] if judged else 0, -(verdict["mean_confidence"] or 0), verdict["id"])


def tally(doc: dict[str, Any], jurors: list[dict[str, Any]], key: dict[str, str], quorum: int) -> dict[str, Any]:
    """The jury's result; void, with no verdicts, when fewer than ``quorum`` jurors answered."""
    usable = [juror for juror in jurors if juror["answers"]]
    result: dict[str, Any] = {
        "schema": SCHEMA_RESULT, "scenario": doc["scenario"], "source": doc["source"],
        "questions_sha256": questions_digest(doc), "quorum": quorum,
        "void": len(usable) < quorum,
        "jurors": [{**{field: juror[field] for field in ("id", "name", "mode", "exit", "tokens", "wall_seconds",
                                                          "problems")},
                    "model": juror.get("model"),
                    "answered": len(juror["answers"]),
                    "quotes_not_found": sum(1 for answer in juror["answers"].values() if not answer["where"])}
                   for juror in jurors],
    }
    if result["void"]:
        result["reason"] = f"{len(usable)} of {len(jurors)} jurors gave usable answers; {quorum} are needed"
        result["verdicts"] = []
    else:
        result["verdicts"] = sorted((judge(question, usable, key.get(question["id"]), quorum)
                                     for question in doc["questions"]), key=rank)
    return result


# ---- the report --------------------------------------------------------------------------


def cell(text: str, limit: int = 160) -> str:
    """One line that cannot break a table."""
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat if len(flat) <= limit else flat[:limit - 3].rstrip("\\") + "..."


def percent(share: float | None) -> str:
    return "-" if share is None else f"{share * 100:.0f} %"


def render_verdict(verdict: dict[str, Any], position: int) -> list[str]:
    unclear = f", {verdict['unclear']} of {verdict['votes']} say the text does not decide it" if verdict["unclear"] else ""
    lines = [f"### {position}. {verdict['id']}: {cell(verdict['text'], 400)}", "",
             f"{verdict['status']}; agreement {percent(verdict['agreement'])}, mean confidence "
             f"{verdict['mean_confidence']}{unclear}. Tests: {verdict['tests']}", ""]
    for ref in verdict["refs"]:
        lines.append(f"- `{ref['where']}`: \"{cell(ref['quote'], 300)}\"")
    lines += ["", "| Answer | Jurors (confidence) | Relied on |", "|---|---|---|"]
    for answer in verdict["answers"]:
        names = ", ".join(f"{juror['id']} ({juror['confidence']})" for juror in answer["jurors"])
        quotes = dict.fromkeys(f"{juror['where'] or 'not in the text'}: \"{cell(juror['quote'])}\""
                               for juror in answer["jurors"] if juror["quote"])
        lines.append(f"| {cell(answer['text'], 300)} | {names} | {'<br>'.join(quotes) or '-'} |")
    lines.append("")
    if "key" in verdict:
        lines += [f"Key: {cell(verdict['key_text'], 300)} ({percent(verdict['key_agreement'])} of the jurors).", ""]
    if "cannot_tell" in verdict:
        lines += [f"The question's author could not tell either: {verdict['cannot_tell']}", ""]
    return lines


def render_report(result: dict[str, Any]) -> str:
    lines = [f"# Statement jury: {result['scenario']}", ""]
    verdicts = result["verdicts"]
    if result["void"]:
        lines += [f"**Void: {result['reason']}. This run says nothing about the statement.**", ""]
    else:
        count = Counter(verdict["status"] for verdict in verdicts)
        lines += [f"{len(verdicts)} questions: {count['split']} split, {count['one dissent']} with one dissent, "
                  f"{count['agreed']} agreed, {count['not judged']} not judged (fewer than {result['quorum']} "
                  "answers). The top of the list is the statement's ambiguity list.", ""]
        misleading = [verdict for verdict in verdicts if verdict.get("misleads")]
        if misleading:
            lines += ["## Read against the key", "",
                      "Most jurors gave an answer the scenario owner says is wrong. Repair these whatever their rank.",
                      "", "| Question | Jurors read | Key |", "|---|---|---|"]
            lines += [f"| {verdict['id']} | {cell(' / '.join(verdict['modal_text']))} | {cell(verdict['key_text'])} |"
                      for verdict in misleading]
            lines.append("")
        keyed = any("key" in verdict for verdict in verdicts)
        lines += ["## Ranking", "",
                  "| # | Question | Status | Agreement | Unclear | Confidence |" + (" Key |" if keyed else "")
                  + " Most common answer |", "|---:|---|---|---:|---:|---:|" + ("---:|" if keyed else "") + "---|"]
        for position, verdict in enumerate(verdicts, 1):
            key = f" {percent(verdict.get('key_agreement'))} |" if keyed else ""
            modal = cell(" / ".join(verdict["modal_text"])) or "none"
            lines.append(f"| {position} | {verdict['id']} | {verdict['status']} | {percent(verdict['agreement'])} | "
                         f"{verdict['unclear']} | {verdict['mean_confidence']} |{key} {modal} |")
        lines += ["", "## Where the readers differ", ""]
        shown = [(position, verdict) for position, verdict in enumerate(verdicts, 1)
                 if verdict["status"] in ("split", "one dissent") or verdict.get("misleads")]
        for position, verdict in shown:
            lines += render_verdict(verdict, position)
        if not shown:
            lines += ["Nowhere: every judged question has one answer.", ""]
    models = Counter(juror.get("model") or "not recorded" for juror in result["jurors"])
    lines += ["## Jurors", ""]
    if len(models) > 1:
        lines += ["Mixed jury: " + "; ".join(
            f"{model}: {', '.join(j['id'] for j in result['jurors'] if (j.get('model') or 'not recorded') == model)}"
            for model in models) + ".", ""]
    lines += ["| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |",
              "|---|---:|---:|---:|---:|---|"]
    for juror in result["jurors"]:
        tokens = juror["tokens"]
        lines.append(f"| {juror['id']} | {juror['exit']} | {juror['answered']} | {juror['quotes_not_found']} | "
                     f"{tokens['input']}/{tokens['output']} | {cell('; '.join(juror['problems']), 300) or '-'} |")
    return "\n".join(lines) + "\n"


# ---- commands ----------------------------------------------------------------------------


def cmd_extract(args: argparse.Namespace) -> int:
    documents = jury_extract.load_surface(Path(args.surface))
    out = Path(args.out)
    questions = load_json(out, SCHEMA_QUESTIONS).get("questions", []) if out.exists() else []
    doc = {"schema": SCHEMA_QUESTIONS, "scenario": args.scenario, "source": jury_extract.digests(documents),
           "questions": questions, "extraction": jury_extract.extract(documents)}
    out.parent.mkdir(parents=True, exist_ok=True)
    dump(out, doc)
    print(f"{out}: " + ", ".join(f"{len(found)} {kind}" for kind, found in doc["extraction"].items())
          + f", {len(questions)} questions kept")
    check_questions(doc, documents)  # after writing: kept questions may quote lines that moved
    return 0


def render_draft_prompt(documents: list[jury_extract.Document], doc: dict[str, Any], count: int) -> str:
    rules = "\n".join(f"- {rule['where']}: {rule['text']}" for rule in doc["extraction"]["rules"])
    templates = "\n".join(f"- {name}: {text}" for name, text in TEMPLATES.items())
    return f"""Below are the statement of a lab assignment and its headers, with line numbers added.

{render_surface(documents)}
# Sentences that state a rule

{rules}

# Your job

Write {count} closed questions that find out whether two careful readers understand this text the same way. Aim at
rules stated in two places, limits whose edge is not given, terms used without a definition and sentences with two
readings. Do not ask what one sentence answers outright. Do not hint at the answer. Use these templates:

{templates}

Reply with one JSON object and nothing else:

{{"questions": [
 {{"id": "xx-01", "template": "boundary", "text": "<question>", "options": {{"A": "<text>", "B": "<text>"}},
  "refs": [{{"where": "<path>:<line>", "quote": "<words copied from that line>"}}], "tests": "<what may be ambiguous>"}},
 {{"id": "xx-02", "template": "deadline", "text": "<question>", "unit": "ms", "refs": [...], "tests": "..."}}]}}

A question has options (two to six, A, B, ...) or a unit, never both. If the text does not decide a question, add
"cannot_tell": "<why>".
"""


def cmd_draft(args: argparse.Namespace) -> int:
    """Step (b) by a model: the questions go to a new file for a person to review."""
    documents = jury_extract.load_surface(Path(args.surface))
    source = Path(args.questions)
    doc = load_json(source, SCHEMA_QUESTIONS)
    check_questions({**doc, "questions": []}, documents)
    out = Path(args.out).resolve()
    refuse_repository(out)
    stamp = session.utc_stamp().strftime("%Y%m%dT%H%M%SZ")
    message = render_draft_prompt(documents, doc, args.count)
    call = call_launcher(out / f"draft-{stamp}", f"jury-draft-{doc['scenario']}--{stamp}", message,
                         "You review lab assignments for ambiguous wording. You use no tools.\n", "high", args)
    reply = find_object(call["text"], "questions")
    if call["exit"] != 0 or reply is None:
        print(f"draft: void: launcher exit {call['exit']}, no question list in the reply", file=sys.stderr)
        return 3
    good, bad = [], []
    for question in reply["questions"]:
        problems = question_problems(question, documents)
        if not problems and question["id"] in {kept["id"] for kept in good}:
            problems = [f"{question['id']}: repeated"]
        bad += problems
        if not problems:
            good.append(question)
    path = out / "questions-draft.json"
    dump(path, {**doc, "questions": good})
    print(f"{path}: {len(good)} questions to review, {len(reply['questions']) - len(good)} refused")
    for problem in bad:
        print(f"- {problem}", file=sys.stderr)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    doc = load_questions(Path(args.questions), jury_extract.load_surface(Path(args.surface)))
    load_key(args.key, doc)
    unsure = [question["id"] for question in doc["questions"] if "cannot_tell" in question]
    print(f"{args.questions}: {len(doc['questions'])} questions, {len(unsure)} the author could not answer"
          + (f" ({', '.join(unsure)})" if unsure else ""))
    return 0


def persona_path(name: str) -> Path:
    return Path(name) if name.endswith((".yaml", ".yml")) else LIBRARY / f"{name}.yaml"


def cmd_prompt(args: argparse.Namespace) -> int:
    documents = jury_extract.load_surface(Path(args.surface))
    doc = load_questions(Path(args.questions), documents)
    persona = session.load_persona(persona_path(args.persona))
    print(render_reader(persona))
    print(render_prompt(documents, doc["questions"], persona["id"]), end="")
    return 0


def model_of(provider: dict[str, str] | None, base_config: Path) -> str:
    if provider:
        return f"{provider['id']}/{provider['model']}"
    return str(json.loads(base_config.read_text(encoding="utf-8")).get("model") or "base config")


def ask_juror(juror: dict[str, Any], doc: dict[str, Any], documents: list[jury_extract.Document], out: Path,
              stamp: str, args: argparse.Namespace) -> None:
    """One launcher call; leaves juror.json, from which tally counts. An earlier void try is set aside."""
    persona, name = juror["persona"], juror["id"]
    directory = out / "jurors" / name
    if directory.exists():
        (out / "void").mkdir(exist_ok=True)
        directory.rename(out / "void" / f"{name}--before-{stamp}")
    call = call_launcher(directory, f"jury-{doc['scenario']}--{name}--{stamp}",
                         render_prompt(documents, doc["questions"], name), render_reader(persona),
                         persona.get("reasoning_effort", "medium"), args, juror["provider"])
    dump(directory / "juror.json", {"id": name, "name": persona["name"],
                                    "model": model_of(juror["provider"], Path(args.base_config)),
                                    "mode": persona.get("mode", "solve"), **call})


def load_juror(directory: Path, questions: list[dict[str, Any]],
               documents: list[jury_extract.Document]) -> dict[str, Any]:
    juror = json.loads((directory / "juror.json").read_text(encoding="utf-8"))
    answers, problems = read_answers(juror["text"], questions, juror["id"], documents)
    if juror["exit"] != 0:
        answers, problems = {}, [f"launcher exit {juror['exit']}"]
    elif juror["edited"]:
        answers, problems = {}, [f"wrote into the workspace: {', '.join(juror['edited'][:5])}"]
    return {**juror, "answers": answers, "problems": problems}


def finish(doc: dict[str, Any], documents: list[jury_extract.Document], out: Path, key: dict[str, str],
           quorum: int) -> int:
    jurors = [load_juror(path.parent, doc["questions"], documents)
              for path in sorted((out / "jurors").glob("*/juror.json"))]
    result = tally(doc, jurors, key, quorum)
    dump(out / "jury.json", result)
    report = out / f"JURY-{doc['scenario']}.md"
    session.write_atomic(report, render_report(result))
    print(report)
    if result["void"]:
        print(f"jury: void: {result['reason']}", file=sys.stderr)
        return 3
    return 0


def open_run(out: Path, doc: dict[str, Any], create: bool) -> None:
    """Tie a run directory to one question set, so answers to other questions are never counted."""
    record = {"scenario": doc["scenario"], "questions_sha256": questions_digest(doc), "source": doc["source"]}
    path = out / "run.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != record:
            raise JuryError(f"{out} holds the answers to another question set or surface; choose a new --out")
    elif create:
        out.mkdir(parents=True, exist_ok=True)
        dump(path, record)
    else:
        raise JuryError(f"{out} is not a jury run (no run.json)")


def cmd_ask(args: argparse.Namespace) -> int:
    documents = jury_extract.load_surface(Path(args.surface))
    doc = load_questions(Path(args.questions), documents)
    key = load_key(args.key, doc)
    jurors = parse_jurors(args.jurors, load_providers(args.providers))
    for provider in filter(None, (juror["provider"] for juror in jurors)):
        if not os.environ.get(provider["key_env"]):
            raise JuryError(f"provider {provider['id']}: the environment variable {provider['key_env']} is not set")
    if len(jurors) < args.quorum:
        raise JuryError(f"{len(jurors)} jurors cannot reach the quorum of {args.quorum}")
    out = Path(args.out).resolve()
    refuse_repository(out)
    open_run(out, doc, create=True)
    waiting = [juror for juror in jurors
               if not (out / "jurors" / juror["id"] / "juror.json").exists()
               or not load_juror(out / "jurors" / juror["id"], doc["questions"], documents)["answers"]]
    stamp = session.utc_stamp().strftime("%Y%m%dT%H%M%SZ")
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for _ in pool.map(lambda juror: ask_juror(juror, doc, documents, out, stamp, args), waiting):
            pass
    return finish(doc, documents, out, key, args.quorum)


def cmd_tally(args: argparse.Namespace) -> int:
    documents = jury_extract.load_surface(Path(args.surface))
    doc = load_questions(Path(args.questions), documents)
    out = Path(args.out).resolve()
    open_run(out, doc, create=False)
    return finish(doc, documents, out, load_key(args.key, doc), args.quorum)


def positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {
        "extract": (cmd_extract, "list numbers, rules and names of a surface; keeps questions already in --out"),
        "draft": (cmd_draft, "let a model write questions for review (one launcher call)"),
        "check": (cmd_check, "validate a question file, its quotations and an answer key"),
        "prompt": (cmd_prompt, "print the brief and the prompt of one juror"),
        "ask": (cmd_ask, "ask the jurors (one launcher call each) and tally; run again to ask missing jurors"),
        "tally": (cmd_tally, "count the saved answers of a run again, for example with a key"),
    }
    parsers = {}
    for name, (function, text) in commands.items():
        parsers[name] = sub.add_parser(name, help=text, description=text)
        parsers[name].set_defaults(function=function)
        parsers[name].add_argument("--surface", required=True, help="directory with problem/ and firmware/")
    parsers["extract"].add_argument("--scenario", required=True, help="name used in the files, e.g. pressguard-ps10")
    parsers["extract"].add_argument("--out", required=True, help="the question file to write or refresh")
    for name in ("draft", "check", "prompt", "ask", "tally"):
        parsers[name].add_argument("--questions", required=True, help="question file (jury.questions/1)")
    for name in ("check", "ask", "tally"):
        parsers[name].add_argument("--key", type=Path, default=None, help="jury-key.json of the scenario owner")
    parsers["prompt"].add_argument("--persona", required=True, help="library id or a persona file")
    parsers["draft"].add_argument("--count", type=positive, default=20)
    for name in ("draft", "ask", "tally"):
        parsers[name].add_argument("--out", required=True, help="run directory, outside every git repository")
    for name in ("ask", "tally"):
        parsers[name].add_argument("--quorum", type=positive, default=QUORUM, help="answers a verdict needs")
    parsers["ask"].add_argument("--jurors", default=DEFAULT_JURORS, help="comma-separated library ids or files; PERSONA@PROVIDER asks a model of --providers")
    parsers["ask"].add_argument("--providers", type=Path, default=None,
                                help="jury.providers/1 file: further models, their keys named by environment variable")
    parsers["ask"].add_argument("--parallel", type=positive, default=3, help="launcher calls at a time")
    for name in ("draft", "ask"):
        parsers[name].add_argument("--launcher", default=str(session.LAUNCHER))
        parsers[name].add_argument("--runs-dir", default=str(session.RUNS_DIR))
        parsers[name].add_argument("--base-config", default=str(session.BASE_CONFIG))
        parsers[name].add_argument("--timeout", type=positive, default=JUROR_TIMEOUT, help="seconds per call")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.function(args)
    except (ValueError, FileNotFoundError) as exc:  # JuryError is a ValueError
        print(f"jury: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
