"""Verdicts on the facts of ``scenario_registry``: is a scenario fit for a persona round?

``judge(entry)`` is a pure function of one registry entry, so a gate result can be repeated
from a committed registry.json. The items are described in factory/SCENARIO_CONTRACT.md,
section "Gate before a persona round".
"""

from __future__ import annotations

from typing import Any, NamedTuple

import scenario_registry as reg

MAX_TYPED_LINES = 250
MIN_MARGIN = 0.25
MARGIN_TOLERANCE = 0.005
KIT_WITH_VOID_RUNS = (1, 2, 0)
PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"


class Item(NamedTuple):
    key: str
    title: str
    status: str
    evidence: str
    label: str = ""  # what the table shows when it says more than the status

    @property
    def shown(self) -> str:
        return self.label or self.status


def named(rows: list[dict[str, Any]], limit: int = 6) -> str:
    words = [f"{('L' + r['level'] + ' ') if r['level'] else ''}{r['name']} ({r['verdict']}"
             f"{', class ' + r['class'] if r['class'] else ''})" for r in rows]
    return ", ".join(words[:limit]) + (f" and {len(words) - limit} more" if len(words) > limit else "")


def size(entry: dict[str, Any]) -> tuple[str, str]:
    words, statuses = [], []
    for level in entry["size"]:
        where = f"level {level['level']}: " if level["level"] else ""
        if level["typed"] is None:
            statuses.append(UNKNOWN)
            words.append(where + level["note"])
            continue
        statuses.append(FAIL if level["typed"] > MAX_TYPED_LINES else PASS)
        words.append(f"{where}{level['typed']} typed lines ({level['starter']} to {level['reference']})"
                     + (f", {level['note']}" if level["note"] else ""))
    return worst(statuses), "; ".join(words) + f"; limit {MAX_TYPED_LINES} per level"


def worst(statuses: list[str]) -> str:
    return next((s for s in (FAIL, UNKNOWN) if s in statuses), PASS)


def evidence_table(entry: dict[str, Any]) -> tuple[str, str]:
    facts = entry["evidence"]
    if not facts["file"]:
        return UNKNOWN, facts["near"] or "no table with an evidence source column and a can-write column in docs/"
    missing = facts["checks_missing"]
    if missing:
        return UNKNOWN, f"{facts['file']} has the table, but these checks are not in it: {', '.join(missing)}"
    return PASS, f"{facts['file']}: {facts['header']}"


def mutants(entry: dict[str, Any]) -> tuple[str, str]:
    facts = entry["mutants"]
    if not facts["expected_files"]:
        return FAIL, f"no EXPECTED under trusted/ or tests/ ({facts['patches']} mutant patches)"
    if not facts["mutants"]:
        return FAIL, f"{facts['expected_files'][0]} has no readable mutant row"
    if facts["unexcused"]:
        return FAIL, f"not killed by a run check on every setting and not excused: {named(facts['unexcused'])}"
    where = ", ".join(facts["expected_files"])
    if facts["unparsed"]:
        return UNKNOWN, f"{len(facts['unparsed'])} lines not parsed, first: {facts['unparsed'][0]}"
    if facts["patches_without_row"]:
        return UNKNOWN, f"patches without a row in {where}: {', '.join(facts['patches_without_row'])}"
    excused = "; ".join(f"{cls}: {', '.join(names)}" for cls, names in facts["classes"].items())
    return PASS, (f"{facts['mutants']} mutants in {where}, which expects no unexcused survivor"
                  + (f" ({excused})" if excused else ""))


def split_mutants(entry: dict[str, Any]) -> tuple[str, str]:
    patches = entry["mutants"]["split_patches"]
    if patches:
        return PASS, f"{len(patches)} patches with an __arm__ branch: {', '.join(patches)}"
    host = [c for c in entry["manifest"]["checks"] or [] if reg.HOST_CHECK.match(c) and c != "build"]
    return UNKNOWN, ("no patch contains __arm__; " +
                     (f"the host suite check is {', '.join(host)}" if host else "no host suite among the declared checks"))


def version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split(".") if part.isdigit())


def void_runs(entry: dict[str, Any]) -> tuple[str, str]:
    facts = entry["void"]
    if facts["calls"]:
        return PASS, f"infrastructure_error called at {', '.join(facts['calls'])}"
    if facts["kit_version"]:
        good = version(facts["kit_version"]) >= KIT_WITH_VOID_RUNS
        return (PASS if good else FAIL), (f"no infrastructure_error call; labkit {facts['kit_version']}, "
                                          f"named by {facts['kit_from']}")
    if facts["base_image"]:
        return UNKNOWN, (f"no infrastructure_error call; labkit comes from {facts['base_image']}, "
                         "a tag that does not say which labkit is in it")
    return FAIL, "no infrastructure_error call, no labkit in the tree and no lab base image in docker/Dockerfile"


def some(places: list[str], limit: int = 4) -> str:
    return ", ".join(places[:limit]) + (f" and {len(places) - limit} more" if len(places) > limit else "")


def sandbox(entry: dict[str, Any]) -> tuple[str, str]:
    facts, declared = entry["run"], "trusted-inputs" in (entry["manifest"]["checks"] or [])
    if facts["mutants_in_image"]:
        return FAIL, f"the mutants are copied into the image at {some(facts['mutants_in_image'])}"
    if facts["sandbox"]:
        if declared:
            return PASS, f"labkit.sandbox at {some(facts['sandbox'])}; trusted-inputs is a check"
        return UNKNOWN, f"labkit.sandbox at {some(facts['sandbox'])}, but trusted-inputs is not among the checks"
    if facts["other_user"]:
        return UNKNOWN, f"a user change of its own at {some(facts['other_user'])}, not labkit.sandbox: compare it with SANDBOX.md"
    if facts["builds"]:
        return FAIL, f"no labkit.sandbox and no other user: root builds at {some(facts['builds'])}"
    return UNKNOWN, "no labkit.sandbox and no build command found in the harness"


def completion(entry: dict[str, Any]) -> tuple[str, str]:
    facts, declared = entry["run"], "run-completes" in (entry["manifest"]["checks"] or [])
    if facts["completion"]:
        if declared:
            return PASS, f"labkit.completion at {some(facts['completion'])}; run-completes is a check"
        return UNKNOWN, f"labkit.completion at {some(facts['completion'])}, but run-completes is not among the checks"
    if facts["renode_starts"]:
        return FAIL, f"no labkit.completion: Renode starts at {some(facts['renode_starts'])}, its logs are judged as they are"
    return UNKNOWN, "no labkit.completion, and no start of Renode found in the harness"


def baseline(entry: dict[str, Any]) -> tuple[str, str]:
    manifest = entry["manifest"]
    if not manifest["present"]:
        return FAIL, "no scenario.yaml"
    declared = manifest["baseline"]
    if declared is None:
        return FAIL, "scenario.yaml has no baseline"
    if isinstance(declared, dict):
        missing = [level for level in manifest["levels"] if level not in declared]
        if missing:
            return FAIL, f"scenario.yaml has no baseline for level {', '.join(missing)}"
    lists = declared.values() if isinstance(declared, dict) else [declared]
    strangers = sorted({c for ids in lists for c in ids or []} - set(manifest["checks"] or []))
    if strangers:
        return FAIL, f"baseline names ids that are not in checks: {', '.join(strangers)}"
    return PASS, f"scenario.yaml baseline: {reg.baseline_label(manifest)} of {len(manifest['checks'] or [])} checks"


def last_rounds(rounds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The last round, or the last round of each level when that round's image tag names one."""
    if not rounds:
        return []
    if rounds[-1]["level"] is None:
        return [rounds[-1]]
    last = {r["level"]: r for r in rounds if r["level"]}
    return [last[level] for level in sorted(last)]


def difficulty(entry: dict[str, Any]) -> tuple[str, str, str]:
    rounds = last_rounds(entry["rounds"])
    if not rounds:
        return UNKNOWN, "no persona round", ""
    labels, words = [], []
    for r in rounds:
        if r["first_run_passes_no_hint"] == r["sessions"]:
            labels.append("FAIL-EASY")
        elif r["passed_in_budget"] == 0:
            labels.append("FAIL-HARD")
        else:
            labels.append(PASS)
        words.append(f"{r['tag']}: {r['passed_in_budget']} of {r['sessions']} passed in budget, "
                     f"{r['first_run_passes']} on the first run, hints taken: {r['hints_taken']}")
        if r["tag"] not in entry["persona_images"]:
            words[-1] += f" (the persona image is now {', '.join(entry['persona_images']) or 'none'})"
    failed = [label for label in labels if label != PASS]
    return (FAIL if failed else PASS), "; ".join(words), "/".join(sorted(set(failed)))


def margins(entry: dict[str, Any]) -> tuple[str, str]:
    """Recompute every margin of margins.json: the file's own number is only compared."""
    facts = entry["margins"]
    if not facts["file"]:
        return UNKNOWN, "no margins.json"
    if facts["doc"] is None:
        return UNKNOWN, f"{facts['file']}: {facts['error']}"
    try:
        found, covered = [], set(facts["doc"].get("not_numeric") or [])
        for row in facts["doc"]["margins"]:
            sign = {"max": 1, "min": -1}[row["sense"]]
            scale = abs(float(row.get("scale") or row["limit"]))
            value = sign * (float(row["limit"]) - float(row["worst"])) / scale
            if abs(value - float(row["margin"])) > MARGIN_TOLERANCE:
                return FAIL, f"{facts['file']}: {row['check']} says margin {row['margin']}, its numbers give {value:.3f}"
            covered.add(row["check"])
            found.append((value, f"{row['check']} {row['quantity']} {value:.0%} (worst {row['worst']}, limit "
                                 f"{row['limit']} {row['unit']}, {row['draws']} draws)"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError) as exc:
        return UNKNOWN, f"{facts['file']} does not follow the contract's format: {type(exc).__name__} {exc}"
    found.sort()
    small = [text for value, text in found if value < MIN_MARGIN]
    if small:
        return FAIL, f"under {MIN_MARGIN:.0%}: {'; '.join(small)}"
    missing = [c for c in entry["manifest"]["checks"] or [] if c not in covered]
    if missing or not found:
        return UNKNOWN, f"{facts['file']} says nothing about: {', '.join(missing) or 'any limit'}"
    return PASS, f"smallest margin: {found[0][1]}"


ITEMS = (
    ("a", "size", size),
    ("b", "evidence table", evidence_table),
    ("c", "mutants", mutants),
    ("d", "host/target split", split_mutants),
    ("e", "void runs", void_runs),
    ("f", "baseline", baseline),
    ("g", "ceiling and floor", difficulty),
    ("h", "reference margin", margins),
    ("i", "sandbox", sandbox),
    ("j", "end of the run", completion),
)


def judge(entry: dict[str, Any]) -> list[Item]:
    if entry["error"]:
        return [Item(key, title, UNKNOWN, entry["error"]) for key, title, _ in ITEMS]
    return [Item(key, title, *rule(entry)) for key, title, rule in ITEMS]


def markdown(registry: dict[str, Any]) -> str:
    judged = [(entry, judge(entry)) for entry in registry["scenarios"]]
    lines = ["# Gate before a persona round", "",
             "Generated by `factory/bin/gate --all --markdown`; do not edit. The items are defined in",
             "`factory/SCENARIO_CONTRACT.md`, the facts are in `registry.json`.", "",
             "| Scenario | " + " | ".join(f"({key}) {title}" for key, title, _ in ITEMS) + " |",
             "|---" * (len(ITEMS) + 1) + "|"]
    for entry, items in judged:
        lines.append(f"| {entry['title']} | " + " | ".join(item.shown for item in items) + " |")
    lines += ["", "UNKNOWN means the evidence is missing, not that the item is probably fine."]
    for entry, items in judged:
        lines += ["", f"## {entry['title']} (`{entry['commit'][:7] if entry.get('commit') else 'unreadable'}`)", ""]
        lines += [f"- ({item.key}) {item.title}: **{item.shown}**. {item.evidence.replace('|', '/')}" for item in items]
    return "\n".join(lines) + "\n"
