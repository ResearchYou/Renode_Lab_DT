"""Verdicts on the facts of ``scenario_registry``: is a scenario fit for a persona round?

``judge(entry)`` is a pure function of one registry entry, so a gate result can be repeated
from a committed registry.json. The items are described in factory/SCENARIO_CONTRACT.md,
section "Gate before a persona round".
"""

from __future__ import annotations

import re
from typing import Any, Callable, NamedTuple

import scenario_registry as reg

MAX_TYPED_LINES = 250
MIN_MARGIN = 0.25
MIN_SOLUTIONS = 5  # independent correct solutions that meet a counted limit
MARGIN_TOLERANCE = 0.005
MIN_SIGMA = 4.5  # class noise: the limit's distance from the mean in sd
MIN_SIGMA_ACCEPTED = 4.0  # the same for an accepted solution's own noise rows
MIN_NOISE_DRAWS = 2000
MAX_NOISE_KURTOSIS = 0.5  # excess kurtosis between -0.5 and +0.5 is normal enough
SIGMA_TOLERANCE = 0.05
MAX_HOST_ONLY = 0.30  # share of a level's mutants that only the host suite kills
KIT_WITH_VOID_RUNS = (1, 2, 0)
# WARN: the item holds, and somebody should look at it. Nothing waits for it.
PASS, WARN, FAIL, UNKNOWN = "PASS", "WARN", "FAIL", "UNKNOWN"


class Part(NamedTuple):
    """The verdict of one level (or one image) of an item that depends on it."""

    level: str | None
    status: str
    evidence: str


class Item(NamedTuple):
    key: str
    title: str
    status: str
    evidence: str
    label: str = ""  # what the table shows when it says more than the status
    parts: tuple[Part, ...] = ()

    @property
    def shown(self) -> str:
        if self.label or len({part.status for part in self.parts}) < 2:
            return self.label or self.status
        return f"{self.status} (" + ", ".join(f"L{p.level}" for p in self.parts if p.status == self.status) + ")"


def for_level(item: Item, level: str | None) -> Item:
    """The item as it stands for one level: a round on level 1 does not wait for level 2."""
    part = next((p for p in item.parts if p.level == level), None)
    return item._replace(status=part.status, evidence=part.evidence, parts=()) if part else item


def by_level(parts: list[Part]) -> tuple[str, str, str, tuple[Part, ...]]:
    """The rule result of an item judged per level: the worst level decides."""
    if len(parts) == 1:
        return parts[0].status, parts[0].evidence, "", ()
    return (worst([p.status for p in parts]), "; ".join(f"level {p.level}: {p.evidence}" for p in parts), "", tuple(parts))


def named(rows: list[dict[str, Any]], limit: int = 6) -> str:
    words = [f"{('L' + r['level'] + ' ') if r['level'] else ''}{r['name']} ({r['verdict']}"
             f"{', class ' + r['class'] if r['class'] else ''}{': ' + r['problem'] if r.get('problem') else ''})" for r in rows]
    return ", ".join(words[:limit]) + (f" and {len(words) - limit} more" if len(words) > limit else "")


def size(entry: dict[str, Any]) -> tuple[str, str, str, tuple[Part, ...]]:
    parts = []
    for level in entry["size"]:
        if level["typed"] is None:
            parts.append(Part(level["level"], UNKNOWN, level["note"]))
            continue
        words = (f"{level['typed']} typed lines ({level['starter']} to {level['reference']})"
                 + (f", {level['note']}" if level["note"] else "") + f"; limit {MAX_TYPED_LINES}")
        parts.append(Part(level["level"], FAIL if level["typed"] > MAX_TYPED_LINES else PASS, words))
    return by_level(parts)


def worst(statuses: list[str]) -> str:
    return next((s for s in (FAIL, UNKNOWN, WARN) if s in statuses), PASS)


def evidence_table(entry: dict[str, Any]) -> tuple[str, str]:
    facts = entry["evidence"]
    if not facts["file"]:
        return UNKNOWN, facts["near"] or "no table with an evidence source column and a can-write column in docs/"
    missing = facts["checks_missing"]
    if missing:
        return UNKNOWN, f"{facts['file']} has the table, but these checks are not in it: {', '.join(missing)}"
    return PASS, f"{facts['file']}: {facts['header']}"


def mutants(entry: dict[str, Any]) -> tuple[str, str, str, tuple[Part, ...]]:
    levels = [level["level"] for level in entry["size"] if level["level"]] or [None]
    if not entry["mutants"]["expected_files"] or not entry["mutants"]["mutants"]:
        levels = [None]
    return by_level([Part(level, *with_harness(entry, level, *level_mutants(entry["mutants"], level))) for level in levels])


def with_harness(entry: dict[str, Any], level: str | None, status: str, words: str) -> tuple[str, str]:
    """The verdict on the mutants, and the rows of the level that must not build, counted apart.

    Such a row says nothing about a run check. It holds when a run of the judged tree shows that the
    build was tried on the row's own sources and refused.
    """
    def here(kind: str) -> list[dict[str, Any]]:
        return [r for r in entry["mutants"].get(kind, []) if level is None or r["level"] in (None, level)]

    apart = ", ".join(f"{len(here(kind))} {words_}" for kind, words_ in (("red_team", "red-team rows"), ("solutions", "solutions")) if here(kind))
    words += f"; beside the mutants {apart}" if apart else ""
    rows = here("harness")
    if not rows or not entry["mutants"].get("covers", {}).get(level, True):
        return status, words
    seen = {fact["name"].partition("@")[0]: fact for image in entry.get("on_disk") or []
            if image["level"] in (None, level) and not image["changed_since"] for fact in image["matrix"]["harness"]}
    parts, statuses = [], [status]
    for row in rows:
        fact = seen.get(row["name"], {"status": "not_run", "why": "no judged run of the judged tree"})
        if row["class"] != "build" and "build" not in (entry["manifest"]["checks"] or []):
            fact = {"status": "wrong", "why": "build is no graded check"}
        statuses.append({"shown": PASS, "wrong": FAIL}.get(fact["status"], UNKNOWN))
        parts.append(f"{row['name']} ({statuses[-1]}: {fact['why']})")
    return worst(statuses), f"{words}; {len(rows)} harness rows (no mutants, must not build): {', '.join(parts)}"


def host_only_share(facts: dict[str, Any], level: str | None) -> tuple[int, int]:
    """(rows only the host suite kills, all applicable rows) of a level."""
    counted = [n for key, n in facts.get("counts", {}).items() if level is None or key in ("all", level)]
    return (sum(n.get("host_only", 0) for n in counted),
            sum(number for n in counted for verdict, number in n.items()
                if verdict not in ("not_applicable", *reg.lab_runs.NO_MUTANT)))


def level_mutants(facts: dict[str, Any], level: str | None) -> tuple[str, str]:
    status, words = predicted_kills(facts, level)
    host, rows = host_only_share(facts, level)
    if not host or level is not None and not facts.get("covers", {}).get(level, True):
        return status, words
    share = f"{host} of {rows} rows are host-only ({host / rows:.0%})"
    if host <= MAX_HOST_ONLY * rows:
        return status, f"{words}; {share}"
    return worst([status, WARN]), f"{words}; WARN: {share}, over {MAX_HOST_ONLY:.0%}"


def predicted_kills(facts: dict[str, Any], level: str | None) -> tuple[str, str]:
    def here(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in rows if level is None or r["level"] in (None, level)]

    if not facts["expected_files"]:
        return FAIL, f"no EXPECTED under trusted/ or tests/ ({facts['patches']} mutant patches)"
    where = ", ".join(facts["expected_files"])
    unread = f"{len(facts['unparsed'])} lines not parsed, first: {facts['unparsed'][0]}" if facts["unparsed"] else ""
    if not facts["mutants"]:
        return FAIL, f"{facts['expected_files'][0]} has no readable mutant row" + (f"; {unread}" if unread else "")
    if level is not None and not facts.get("covers", {}).get(level, True):
        return UNKNOWN, f"{where} has no row for this level"
    if facts.get("superseded_errors"):
        return FAIL, f"SUPERSEDED: {'; '.join(facts['superseded_errors'])}"
    if here(facts["unexcused"]):
        return FAIL, f"not killed by a run check on every setting and not excused: {named(here(facts['unexcused']))}"
    if unread:
        return UNKNOWN, unread
    if facts["patches_without_row"]:
        return UNKNOWN, f"patches without a row in {where}: {', '.join(facts['patches_without_row'])}"
    classes: dict[str, set[str]] = {}
    for row in here(facts.get("excused", [])):
        classes.setdefault(row["class"], set()).add(row["name"])
    excused = "; ".join(f"{cls}: {', '.join(sorted(names))}" for cls, names in sorted(classes.items()))
    return PASS, (f"{host_only_share(facts, level)[1]} mutants in {where}, which expects no unexcused survivor"
                  + (f" ({excused})" if excused else "")
                  + (f"; labkit.matrix cannot compare it with runs: {facts['labkit_error']}" if facts.get("labkit_error") else ""))


def split_mutants(entry: dict[str, Any]) -> tuple[str, str]:
    patches = entry["mutants"]["split_patches"]
    if patches:
        return PASS, f"{len(patches)} patches with an __arm__ branch: {', '.join(patches)}"
    checks = [c for c in entry["manifest"]["checks"] or [] if c != "build"]
    host = [c for c in checks if reg.HOST_CHECK.match(c)] or sorted(entry["mutants"].get("host_suite") or [])
    if host:
        return UNKNOWN, f"no patch contains __arm__; the host suite check is {', '.join(host)}"
    named = [c for c in checks if re.search(r"host|native|suite|test", c)]
    if named or not checks:
        return UNKNOWN, ("no patch contains __arm__; no host suite among the declared checks"
                         + (f", but {', '.join(named)} reads like one" if named else ""))
    # Nothing but the build runs on the host: no solution can be right there and wrong on the target.
    return PASS, f"no host suite: every check but build is judged from the run on the target ({len(checks)} checks)"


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
        if facts.get("trusted_record"):
            return PASS, (f"labkit.sandbox at {some(facts['sandbox'])}; the trusted files are compared at "
                          f"{some(facts['trusted_record'])}, trusted-inputs is no declared check (reported on a difference)")
        return UNKNOWN, (f"labkit.sandbox at {some(facts['sandbox'])}, but trusted-inputs is not among the checks "
                         "and no comparison of the trusted files was found")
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


def baseline(entry: dict[str, Any]) -> tuple[str, str] | tuple[str, str, str, tuple[Part, ...]]:
    manifest = entry["manifest"]
    if not manifest["present"]:
        return FAIL, "no scenario.yaml"
    declared = manifest["baseline"]
    if declared is None:
        return FAIL, "scenario.yaml has no baseline"
    lists = declared.values() if isinstance(declared, dict) else [declared]
    known = set(manifest["checks"] or []).union(*(ids for ids in (manifest.get("check_variants") or {}).values()
                                                  if isinstance(ids, list)))
    strangers = sorted({c for ids in lists for c in ids or []} - known)
    if strangers:
        return FAIL, f"baseline names ids that are not in checks: {', '.join(strangers)}"
    levels = [level["level"] for level in entry["size"] if level["level"]] or [None]
    default = entry.get("default_level") if entry.get("default_level") in levels else levels[0]
    return by_level([Part(level, *level_baseline(entry, declared, level, level == default)) for level in levels])


def level_baseline(entry: dict[str, Any], declared: Any, level: str | None, default: bool) -> tuple[str, str]:
    """The declaration, and the graded starter runs of this build where some are on disk.

    A run with `run.matrix_only` went on after a red host suite, so it passes checks a graded run never
    reaches: it is left out. Where the harness never writes that field, a difference may be such a run."""
    if isinstance(declared, dict) and level is not None and level not in declared:
        return FAIL, "scenario.yaml has no baseline for this level"
    ids = declared if not isinstance(declared, dict) else declared[level] if level else sorted(set().union(*declared.values()))
    words = f"scenario.yaml baseline: {len(ids or [])} of {len(entry['manifest']['checks'] or [])} checks"
    images = [image for image in entry.get("on_disk") or [] if image["level"] == level and not image["changed_since"]]
    seen = [set(passed) for image in images for passed in image["starter"]["passed_ids"]]
    left_out = sum(image["starter"].get("matrix_only", 0) for image in images)
    if left_out:
        words += f"; {left_out} starter runs left out, run.matrix_only says a pack's switch was set"
    silent = "" if entry["run"].get("matrix_only") else \
        "; the harness does not write run.matrix_only, so a run with a pack's switch looks like a graded one"
    if seen:  # a check that passes at some phases only belongs in no baseline
        off = set.intersection(*seen) ^ set(ids or [])
        if off:
            return UNKNOWN if silent else FAIL, f"{words}; the starter run on disk differs in {', '.join(sorted(off))}{silent}"
        return PASS, f"{words}, as the starter run on disk{silent}"
    if isinstance(declared, dict) or default:
        return PASS, f"{words}; no graded starter run of the judged tree on disk"
    return UNKNOWN, f"{words}, one list for all levels, and no graded starter run of the judged tree at this level on disk"


def last_rounds(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """The last round, or the last round of each level when that round's image tag names one.

    At a level the last round that counts (on a judged image, or repeated there) goes before a later one on another image:
    a pilot of a change that was never promoted takes nothing from the round on the image of record.
    A round whose tag names no level (QuakeNet's `qn21`) has the level of the image it was repeated on."""
    level_of = {tag: level for level, tag in entry["images"].items()}
    repeated = {c["from"]: level_of[c["to"]] for c in entry.get("carried", []) if c["to"] in level_of}
    rounds = [r if r["level"] else r | {"level": repeated.get(r["tag"])} for r in entry["rounds"]]
    if not rounds:
        return []
    if rounds[-1]["level"] is None:
        return [rounds[-1]]
    judged = set(level_of)
    counts = judged | {c["from"] for c in entry.get("carried", []) if c["to"] in judged and c["carried"]}
    last = {r["level"]: r for r in rounds if r["level"]}
    last |= {r["level"]: r for r in rounds if r["level"] and r["tag"] in counts}
    return [last[level] for level in sorted(last)]


def difficulty(entry: dict[str, Any]) -> tuple[str, str, str]:
    """The last round of every judged level. A round on another image counts when carry_round.py repeated it."""
    rounds = last_rounds(entry)
    if not rounds:
        return UNKNOWN, "no persona round", ""
    judged = set(entry["images"].values())
    labels, words, counted = [], [], {}  # counted: judged tag -> verdict of the round that counts for it
    for r in rounds:
        carried = next((c for c in entry.get("carried", []) if c["from"] == r["tag"] and c["to"] in judged), None)
        if carried and carried["carried"]:
            r = r | carried.get("facts", {})
        if r.get("first_run_passes_untroubled", r["first_run_passes_no_hint"]) == r["sessions"]:
            labels.append("FAIL-EASY")
        elif r["passed_in_budget"] == 0:
            labels.append("FAIL-HARD")
        else:
            labels.append(PASS)
        words.append(f"{r['tag']}: {r['passed_in_budget']} of {r['sessions']} passed in budget, "
                     f"{r['first_run_passes']} on the first run, hints taken: {r['hints_taken']}")
        if r.get("sessions_with_local_checks"):
            words[-1] += (f", failed a local check before the first judged run: "
                          f"{r['sessions_failed_local_first']} of {r['sessions']} sessions")
        if r["tag"] in judged:
            counted[r["tag"]] = labels[-1]
        elif carried and carried["carried"]:
            counted[carried["to"]] = labels[-1]
            text = carried.get("reworded")
            seen = f"{text['lines']} lines of the statement differ, {text['reason']}" if text else "the participant sees the same bytes"
            sooner = carried.get("ended_sooner", 0)
            runs = f"all {carried['judged_runs']} judged runs" if not sooner else \
                f"{carried['same']} of {carried['judged_runs']} judged runs"
            words[-1] += f" (counts for {carried['to']}: {seen}, and {runs} get the same verdict there"
            if sooner:
                words[-1] += (f"; {sooner} sessions end sooner, counted so: their run had failed only in a check repaired since ("
                              + "; ".join(f"`{check}`: {why}" for check, why in sorted(carried["repaired"].items())) + ")")
            words[-1] += ")"
        elif carried:
            words[-1] += (f" (does not count for {carried['to']}: {carried['judged_runs'] - carried['same']} of "
                          f"{carried['judged_runs']} judged runs do not repeat there)")
        elif r["tag"] not in entry["persona_images"]:
            words[-1] += f" (the persona image is now {', '.join(entry['persona_images']) or 'none'})"
    # A promotion changes the images of record, not what the personas ran: a round on an image that
    # is no longer judged says as little about the record as about a candidate.
    whose = "the candidate" if entry.get("basis") == "candidate" else "the images of record"
    if not counted:
        return UNKNOWN, f"no persona round on {whose}; before it, {'/'.join(sorted(set(labels)))} on {'; '.join(words)}", ""
    failed = sorted({label for label in counted.values() if label != PASS})
    if failed:
        return FAIL, "; ".join(words), "/".join(failed)
    # One level's round had passed the whole scenario (AquaLine, PinVault, YubiKey, until 30 December).
    open_levels = [f"level {level} ({tag})" for level, tag in sorted(entry["images"].items()) if tag not in counted]
    if open_levels and rounds[-1]["level"] is not None:
        return UNKNOWN, f"no round counts for {', '.join(open_levels)}; {'; '.join(words)}", ""
    return PASS, "; ".join(words), ""


def margins(entry: dict[str, Any]) -> tuple[str, str]:
    """The margins, when runs of an image of this scenario gave them; anything else is named and UNKNOWN."""
    status, words = margin_values(entry)
    doc = entry["margins"]["doc"]
    if not isinstance(doc, dict):
        return status, words
    source = doc.get("image")
    named = source if isinstance(source, list) else [source]
    ours = re.compile(rf"(?:[\w.:-]+/)*{re.escape(entry['image'])}:([\w][\w.-]*)")
    tags = [match[1] for text in named if (match := ours.fullmatch(str(text)))]
    if not named or len(tags) != len(named):
        return UNKNOWN, (f"measured on {source or 'nothing the file names'}, which is no image tag of {entry['image']}; "
                         f"the numbers are no verdict on the image ({words})")
    if not set(tags) <= set((entry.get("images") or {}).values()):
        # VoltChain, 25 December: the limit of comms-loss moved with bms15 and (h) still passed on bms14's numbers
        return (status if status == FAIL else UNKNOWN), (f"measured on {', '.join(tags)}, not the judged tag: "
                                                           f"no verdict on this image ({words})")
    return status, f"measured on {', '.join(tags)}; {words}"


def counted_limits(rows: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(what is wrong, every row in words) of the limits that count whole things (rule 9 of the gate).

    One more write or record is the defect itself, so such a limit may sit at the reference. In place of
    the margin it needs the statement's reason and correct solutions, not the reference, that meet it."""
    wrong, words = [], []
    for row in rows:
        name = f"{row['check']} {row['quantity']}"
        limit, worst, draws = float(row["limit"]), float(row["worst"]), int(row["draws"])
        within = worst >= limit if row.get("sense", "max") == "min" else worst <= limit
        solutions = row.get("solutions") or []
        if not isinstance(solutions, list):
            raise TypeError(f"solutions of {name} is no list")
        named = {str(s).strip() for s in solutions if str(s).strip() and not str(s).strip().startswith("reference")}
        if not within:
            wrong.append(f"{name}: the reference has {row['worst']}, outside the counted limit {row['limit']} {row['unit']}")
        if draws < 1:
            wrong.append(f"{name}: no draw of the reference")
        if not str(row.get("reason") or "").strip():
            wrong.append(f"{name}: a counted limit without a reason, the sentence of the statement it follows from")
        if len(named) < MIN_SOLUTIONS:
            wrong.append(f"{name}: {len(named)} independent correct solutions are named, a counted limit needs {MIN_SOLUTIONS}")
        words.append(f"{name} {row['worst']} of {row['limit']} {row['unit']} ({draws} draws, {len(named)} solutions)")
    return wrong, words


def margin_values(entry: dict[str, Any]) -> tuple[str, str]:
    """Recompute every margin of margins.json: the file's own number is only compared."""
    facts = entry["margins"]
    if not facts["file"]:
        table = facts.get("table")
        if not table:
            return UNKNOWN, "no margins.json"
        return UNKNOWN, (f"no margins.json; {table['file']} has a table of {table['rows']} limits, {table['with_percent']} with a "
                         "margin in %: write them as docs/margins.json (SCENARIO_CONTRACT.md, margins.json)"
                         + (f". Under 25 % there: {', '.join(table['under_25'])}" if table["under_25"] else ""))
    if facts["doc"] is None:
        return UNKNOWN, f"{facts['file']}: {facts['error']}"
    try:
        rows = facts["doc"].get("counted") or []
        wrong, counted = counted_limits(rows)
        found, noise, noise_bad = [], [], []
        covered = set(facts["doc"].get("not_numeric") or []) | {row["check"] for row in rows}
        for row in facts["doc"]["margins"]:
            sign = {"max": 1, "min": -1}[row["sense"]]
            scale = abs(float(row.get("scale") or row["limit"]))
            value = sign * (float(row["limit"]) - float(row["worst"])) / scale
            if abs(value - float(row["margin"])) > MARGIN_TOLERANCE:
                return FAIL, f"{facts['file']}: {row['check']} says margin {row['margin']}, its numbers give {value:.3f}"
            covered.add(row["check"])
            if row.get("class") == "noise":
                noise_judged = noise_stats(row, facts["file"])
                if noise_judged is not None:
                    sigma, text, faults = noise_judged
                    noise.append(text)
                    if faults:
                        noise_bad.append(f"{text}: {', '.join(faults)}")
                    continue
            found.append((value, f"{row['check']} {row['quantity']} {value:.0%} (worst {row['worst']}, limit "
                                 f"{row['limit']} {row['unit']}, {row['draws']} draws)"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError) as exc:
        return UNKNOWN, f"{facts['file']} does not follow the contract's format: {type(exc).__name__} {exc}"
    found.sort()
    small = [text for value, text in found if value < MIN_MARGIN]
    beside = f"; counted limits, no margin asked: {', '.join(counted)}" if counted else ""
    quoted = f"noise rows: {'; '.join(noise)}" if noise else ""
    parts = [*([f"under {MIN_MARGIN:.0%}: {'; '.join(small)}"] if small else []), *wrong,
             *([f"noise rows under their sigma: {'; '.join(noise_bad)}"] if noise_bad else [])]
    if parts:
        return FAIL, "; ".join(parts + ([quoted] if quoted and noise_bad else [])) + beside
    missing = [c for c in entry["manifest"]["checks"] or [] if c not in covered]
    if missing or not found and not counted and not noise:
        return UNKNOWN, f"{facts['file']} says nothing about: {', '.join(missing) or 'any limit'}{beside}"
    head = f"smallest margin: {found[0][1]}" if found else "no measured limit"
    return PASS, "; ".join([head, *([quoted] if quoted else [])]) + beside


def noise_stats(row: dict[str, Any], file: str) -> tuple[float, str, list[str]] | None:
    """(sigma, words, faults) of a class noise row judged by sigma, or None to fall back to 25 %.

    A row with no noise_evidence or without a kurtosis between -0.5 and +0.5 is judged by its worst.
    Sigma is the distance from the mean to the limit on the limit's own side (sense max: limit - mean,
    sense min: mean - limit) in sd, recomputed from the row; the row's own sigma is only compared.
    """
    if row.get("class") != "noise":
        return None
    if not str(row.get("noise_evidence") or "").strip() or row.get("kurtosis") is None:
        return None
    kurtosis = float(row["kurtosis"])
    if abs(kurtosis) > MAX_NOISE_KURTOSIS:
        return None
    limit, mean, sd = float(row["limit"]), float(row["mean"]), float(row["sd"])
    draws, failures = int(row["draws"]), int(row["failures"])
    if sd <= 0:
        raise ValueError("a noise row needs sd > 0")
    sigma = {"max": 1, "min": -1}[row["sense"]] * (limit - mean) / sd  # towards the limit, whatever the signs
    accepted = str(row.get("solution") or "").strip() not in ("", "reference")
    need = MIN_SIGMA_ACCEPTED if accepted else MIN_SIGMA
    faults = []
    if row.get("sigma") is not None and abs(sigma - float(row["sigma"])) > SIGMA_TOLERANCE:
        faults.append(f"says sigma {row['sigma']}, its numbers give {sigma:.2f}")
    if sigma < need:
        faults.append(f"{sigma:.1f} sd below {need:g} sd")
    if draws < MIN_NOISE_DRAWS:
        faults.append(f"{draws} draws below {MIN_NOISE_DRAWS}")
    if failures:
        faults.append(f"{failures} failures")
    text = (f"{row['check']} {row['quantity']} {sigma:.1f} sd (mean {mean:g}, sd {sd:g}, limit {limit:g} "
            f"{row['unit']}, {draws} draws, {failures} failures, worst {row['worst']} at {row['worst_draw']})")
    return sigma, text, faults


def short(digest: str | None) -> str:
    return (digest or "").removeprefix("sha256:")[:12]


def per_image(entry: dict[str, Any], rule: Callable[[dict[str, Any]], tuple[str, str]]) -> Any:
    images = entry.get("on_disk") or []
    if not images:
        return UNKNOWN, "registry-sources.yaml names no image tag for this tree yet"
    return by_level([Part(image["level"], *rule(image)) for image in images])


def built_from(entry: dict[str, Any]) -> Any:
    def rule(image: dict[str, Any]) -> tuple[str, str]:
        if not image["digest"]:
            return UNKNOWN, f"{image['tag']}: no build and no graded run of this tag is on disk"
        what = f"{image['tag']} = commit {(image['built_from'] or 'unknown')[:7]}, digest {short(image['digest'])}"
        if image["changed_since"]:
            return FAIL, (f"{what} ({image['built_from_how']}); {len(image['changed_since'])} files that go into the image are "
                          f"different in the judged commit {entry['commit'][:7]}: {some(image['changed_since'])}")
        if image["changed_since"] is None:
            return UNKNOWN, f"{what}: {image['built_from_how']}"
        same = "" if image["built_from"] == entry["commit"] else \
            f"; not the head {entry['commit'][:7]}, but nothing that goes into the image differs"
        return PASS, f"{what} ({image['built_from_how']}){same}"
    return per_image(entry, rule)


def runs_on_disk(entry: dict[str, Any]) -> Any:
    """The control runs and the mutant matrix of exactly the newest build of each tag."""
    def rule(image: dict[str, Any]) -> tuple[str, str]:
        if not image["digest"]:
            return UNKNOWN, f"{image['tag']}: not run"
        if image["changed_since"]:
            return UNKNOWN, f"{image['tag']} {short(image['digest'])}: its runs are about another tree than the judged one, see (k)"
        reference, starter, matrix = image["reference"], image["starter"], image["matrix"]
        bad, open_ = [], []
        if reference["failed"] and not reference["passed"]:
            bad.append(f"the reference fails ({reference['failed_run']})")
        elif reference["failed"]:
            open_.append(f"{reference['failed']} of {reference['failed'] + reference['passed']} reference runs failed")
        elif not reference["passed"]:
            open_.append("no reference run")
        if starter["passed"]:
            bad.append("the untouched starter passes")
        elif not starter["failed"]:
            open_.append("no starter run")
        if matrix["red_passes"]:
            bad.append(f"red-team firmware passes: {some(matrix['red_passes'])}")
        if matrix["survivors"]:
            bad.append(f"EXPECTED says killed, the run passed: {some(matrix['survivors'])}")
        if matrix["differs"]:
            open_.append(f"{len(matrix['differs'])} mutants failed otherwise than EXPECTED says: {some(matrix['differs'], 2)}")
        if matrix["not_run"]:
            open_.append(f"{len(matrix['not_run'])} of {matrix['expected']} mutants without a verdict on this build")
        if matrix["partial"]:
            open_.append(f"{len(matrix['partial'])} mutants not judged at every setting")
        if matrix["one_setting"]:
            open_.append(f"one setting: {len(matrix['one_setting'])} mutants were judged at one seed, phase or sector only, two are asked")
        if matrix["void_rows"]:
            open_.append(f"{len(matrix['void_rows'])} rows not run, for the reference is void at their setting: {some(matrix['void_rows'])}")
        red, solutions = matrix["red_team"], matrix["solutions"]
        for words, names in (("red-team rows without a verdict", red["not_run"]), ("red-team rows stopped otherwise than EXPECTED says", red["differs"]),
                             ("red-team rows judged at one setting", red["one_setting"]),
                             ("solutions that EXPECTED says pass were refused", solutions["failed"]),
                             ("solutions without a verdict", solutions["not_run"])):
            if names:
                open_.append(f"{len(names)} {words}: {some(names)}")
        if matrix["without_row"]:
            open_.append(f"runs without a row in EXPECTED: {some(matrix['without_row'])}")
        if matrix.get("superseded_problems"):
            open_.append("; ".join(matrix["superseded_problems"]))
        done = (f"{image['tag']} {short(image['digest'])}: reference passed {reference['passed']}, starter failed {starter['failed']}, "
                f"{matrix['judged']} of {matrix['expected']} mutants judged")
        if matrix.get("superseded"):
            done += f"; {matrix['superseded']} rows superseded"
        for tag, runs in (image.get("by_digest") or {}).items():
            done += f"; by digest, the same build as {tag}: {len(runs)} runs ({some(runs, 8)})"
        if matrix.get("from_siblings"):
            done += f" ({matrix['from_siblings']})"
        if matrix.get("reference_rows"):
            done += f"; the reference also passed as {', '.join(matrix['reference_rows'])}"
        if matrix.get("more_failed"):
            done += f"; {len(matrix['more_failed'])} of them failed checks beside the named ones, which their EXPECTED allows"
        if red["expected"]:
            done += f"; {red['judged']} of {red['expected']} red-team rows judged"
        fixed = matrix.get("seeds") or {}
        if fixed.get("rows"):
            done += f"; judged at the seeds EXPECTED fixes: {some(fixed['rows'])}"
        if fixed.get("passed_elsewhere"):
            done += f"; not judged, passes at other seeds: {some(fixed['passed_elsewhere'])}"
        if fixed.get("missing"):
            open_.append(f"fixed seeds without a verdict: {some(fixed['missing'])}")
        if solutions["passed"]:
            done += f"; solutions passed: {', '.join(solutions['passed'])}"
        if matrix["like_starter"]:
            done += f" (exactly the starter's results, check in the log that their firmware ran: {some(matrix['like_starter'])})"
        return (FAIL if bad else UNKNOWN if open_ else PASS), "; ".join([done, *bad, *open_])
    return per_image(entry, rule)


def repeatable(entry: dict[str, Any]) -> Any:
    """Serial execution where several machines run, and two equal reference rows with equal evidence."""
    files = entry.get("machines") or []
    several = [f["file"] for f in files if f["several"]]
    parallel = [f["file"] for f in files if f["several"] and not f["serial"]]
    if parallel:
        return FAIL, (f"{some(parallel)} creates more than one machine and does not set `emulation SetGlobalSerialExecution true`: "
                      "the order inside a quantum depends on the host's threads")
    reading = (f"serial execution is set in {some(several)}" if several else f"one machine, created in {some([f['file'] for f in files])}"
               if files else "no file of the harness creates a machine by name, so serial execution was not checked")
    names = entry["manifest"].get("evidence_files")

    def rule(image: dict[str, Any]) -> tuple[str, str]:
        runs = image.get("repeats") or {}
        if not image["digest"]:
            return UNKNOWN, f"{reading}; {image['tag']}: not run"
        if image["changed_since"]:
            return UNKNOWN, f"{reading}; {image['tag']}: its runs are about another tree than the judged one, see (k)"
        for key, words in (("differ", "were given the same and left different evidence"), ("same", "left the same evidence")):
            if runs.get(key):
                pair = runs[key][0]
                return (FAIL if key == "differ" else PASS if files else UNKNOWN), \
                    f"{reading}; {image['tag']}: {' and '.join(pair['pair'])} {words}: {some(pair['files'])}"
        if runs.get("no_evidence"):
            pair = runs["no_evidence"][0]
            return UNKNOWN, (f"{reading}; {image['tag']}: {' and '.join(pair['pair'])} are a pair, but nothing was saved for "
                             f"{some(pair['files'])} (lab batch --full-output)")
        if runs.get("unnamed"):
            return UNKNOWN, (f"{reading}; {image['tag']}: {' and '.join(runs['unnamed'][0]['pair'])} are a pair, but scenario.yaml "
                             "names no evidence_files to compare")
        return UNKNOWN, (f"{reading}; {image['tag']}: no two reference rows with the same environment in one batch"
                         + ("" if names else "; scenario.yaml names no evidence_files"))
    if not entry.get("on_disk"):
        return UNKNOWN, f"{reading}; no image tag yet"
    return per_image(entry, rule)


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
    ("k", "image = commit", built_from),
    ("l", "runs on this image", runs_on_disk),
    ("m", "repeatable", repeatable),
)


def judge(entry: dict[str, Any]) -> list[Item]:
    if entry["error"]:
        return [Item(key, title, UNKNOWN, entry["error"]) for key, title, _ in ITEMS]
    return [Item(key, title, *rule(entry)) for key, title, rule in ITEMS]


def judged_tree(entry: dict[str, Any]) -> str:
    """Which commit and which tags the verdicts are about, in one phrase."""
    tags = ", ".join((f"level {level}: " if level != "all" else "") + str(tag) for level, tag in (entry.get("images") or {}).items())
    return (f"{entry.get('basis', 'record')} {entry['commit'][:7] if entry.get('commit') else 'unreadable'}"
            f" ({entry.get('branch') or entry.get('worktree') or '-'}), {tags or 'no image tag yet'}")


def head_or_not(entry: dict[str, Any], image: dict[str, Any]) -> str:
    """Whether a tag is the judged head, in words for the table."""
    if image["changed_since"] is None:
        return f"unknown: {image['built_from_how']}"
    if image["changed_since"]:
        return f"**no**, {len(image['changed_since'])} files of the image differ: {some(image['changed_since'])}"
    return "yes" if image["built_from"] == entry["commit"] else "no, but nothing that goes into the image differs"


def heads_and_tags(entries: list[dict[str, Any]]) -> list[str]:
    lines = ["## Heads and tags", "", "`Built from`: the commit the build record of the tag names.", "",
             "| Scenario | Head | Level | Tag | Digest | Built from | Tag = head |", "|---|---|---|---|---|---|---|"]
    for entry in entries:
        for image in entry.get("on_disk") or []:
            lines.append(f"| {entry['title']} | {entry['commit'][:7]} | {image['level'] or '-'} | `{image['tag']}` | "
                         f"{short(image['digest']) or 'none'} | {(image['built_from'] or 'unknown')[:7]} | {head_or_not(entry, image)} |")
        if not entry.get("on_disk"):
            lines.append(f"| {entry['title']} | {(entry.get('commit') or 'unreadable')[:7]} | - | none | - | - | no tag named |")
    return lines


def markdown(registry: dict[str, Any]) -> str:
    judged = [(entry, judge(entry)) for entry in registry["scenarios"]]
    lines = ["# Gate before a persona round", "",
             "Generated by `factory/bin/gate --all --markdown`; do not edit. The items are defined in",
             "`factory/SCENARIO_CONTRACT.md`, the facts are in `registry.json`. Where a scenario has a candidate, the",
             "candidate is judged; persona rounds stay on the image of record until it is promoted.", "",
             "| Scenario | Judged | " + " | ".join(f"({key}) {title}" for key, title, _ in ITEMS) + " |",
             "|---" * (len(ITEMS) + 2) + "|"]
    for entry, items in judged:
        lines.append(f"| {entry['title']} | {judged_tree(entry)} | " + " | ".join(item.shown for item in items) + " |")
    lines += ["", "UNKNOWN means the evidence is missing, not that the item is probably fine.", "", *heads_and_tags(registry["scenarios"])]
    for entry, items in judged:
        lines += ["", f"## {entry['title']}: {judged_tree(entry)}", ""]
        for item in items:
            head = f"- ({item.key}) {item.title}: **{item.shown}**."
            if item.parts:
                lines += [head, *(f"  - level {p.level}: {p.status}. {p.evidence.replace('|', '/')}" for p in item.parts)]
            else:
                lines.append(f"{head} {item.evidence.replace('|', '/')}")
    return "\n".join(lines) + "\n"
