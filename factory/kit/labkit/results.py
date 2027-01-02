#!/usr/bin/env python3
"""Collect the outcome of a lab run and write results.json and report.html.

Typical use from a scenario validator::

    results = Results("stm32-modbus-water-plant", "Water plant")
    results.build(True, log_path=build_log)
    results.check("crc", "Frames carry a valid CRC-16", crc_ok, weight=2)
    results.baseline(["build", "boot"])   # what the untouched starter passes (measured)
    results.write(Path("/workspace/output"))

A validator whose own instrument failed records the affected checks with ``passed=None``
(not judged) and calls ``infrastructure_error(text, t=..., events=...)``; the run is then
void and ``write()`` returns 3.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import logs

SCHEMA = "labkit.results/1"
GROUPS = ("build", "functional", "timing", "robustness", "safety", "security", "efficiency")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MAX_SERIES_POINTS = 2000
MAX_TIMELINE = 500
MAX_EVIDENCE = 12
MAX_LINE = 400
MAX_TIMES = 20
MAX_WINDOWS = 100
MAX_VOIDS = 20
VOIDS_BEFORE_FINDING = 2

LEVELS = ("info", "warn", "error")
BUILD_ERROR_LINES = 10
BUILD_FIRST_ERROR_LINES = 12
BUILD_LINKER_LINES = 6
BUILD_LOG_TAIL = 80
TIMELINE_HEAD = 250
TIMELINE_TAIL = 249

_WARNING_RE = re.compile(r"\bwarning:", re.IGNORECASE)
_ERROR_RE = re.compile(r"\berror:", re.IGNORECASE)
_LINKER_RE = re.compile(r"undefined reference to|multiple definition of|region `\w+' overflowed|will not fit in region")
_WEST_RE = re.compile(r"FATAL ERROR: command exited")  # west's last line: it says that the build failed, not why
_COLLECT_RE = re.compile(r"collect2: error: ld returned")  # the same of the linker's driver
_WORK_RE = re.compile(r"/run/labkit-[^/\s]+/(?:work/)?")
_LD_RE = re.compile(r"^\S*\bld(?:\.bfd|\.gold)?: ")
BUILD_SHOWN = 5
BUILD_SHOWN_CHARS = 200


def _clip(text: str, limit: int = MAX_LINE) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def _stride(count: int, limit: int) -> list[int]:
    """Evenly spaced indices covering the whole range, always with first and last."""
    return sorted({round(i * (count - 1) / (limit - 1)) for i in range(limit)})


def _is_error(line: str) -> bool:
    return bool(_ERROR_RE.search(line)) and not _WEST_RE.search(line) and not _COLLECT_RE.search(line)


def _failed_step(lines: list[str]) -> list[str]:
    """What the build step that failed printed, when it was no compiler: ninja names it, prints its command, then its output."""
    start = next((i for i, line in enumerate(lines) if line.startswith("FAILED:")), None)
    out: list[str] = []
    for line in lines[start + 2:] if start is not None else []:
        if line.startswith(("[", "ninja:", "FAILED:")) or _WEST_RE.search(line):
            break
        out.append(line)
    return [line for line in out if line.strip()]


def build_errors(text: str, limit: int = BUILD_SHOWN) -> str:
    """The errors of a failed build for the line of a `build` check: "app/src/a.c:3:5: 'x' undeclared; ... (4 more)".

    The compiler's errors, else the linker's, else what the failed step printed; "" when the log has none of them
    (then ``Outcome.why()`` is all there is). Each is named once, without the directory of the sandbox."""
    lines = text.splitlines()
    found = [line for line in lines if _is_error(line)]
    found = found or [line for line in lines if _LINKER_RE.search(line)] or _failed_step(lines)
    named: dict[str, None] = {}
    for line in found:
        short = _WORK_RE.sub("", _LD_RE.sub("", line.strip())).replace(" (first use in this function)", "")
        short = re.sub(r": (?:fatal )?error: ", ": ", re.sub(r" \[-W[\w=-]+\]$", "", short))
        named.setdefault(_clip(short, BUILD_SHOWN_CHARS))
    shown = "; ".join(list(named)[:limit])
    return shown + (f" ({len(named) - limit} more)" if len(named) > limit else "")


def _message_end(line: str) -> bool:
    """A line that starts another build step or another diagnostic."""
    return bool(_ERROR_RE.search(line) or _WARNING_RE.search(line)
                or line.startswith(("[", "ninja:", "FAILED:", "cmake")))


def _first_error(lines: list[str]) -> list[str]:
    """The first compiler message with its source and note lines, or up to six lines around a linker error, or what
    the failed step printed."""
    start = next((i for i, line in enumerate(lines) if _is_error(line)), None)
    if start is not None:
        end = start + 1
        while end < len(lines) and end - start < BUILD_FIRST_ERROR_LINES and not _message_end(lines[end]):
            end += 1
        return [_clip(line) for line in lines[start:end]]
    start = next((i for i, line in enumerate(lines) if "undefined reference" in line), None)
    if start is None:
        return [_clip(line) for line in _failed_step(lines)[:BUILD_LINKER_LINES]]
    begin = max(0, start - 1)
    if begin < start and _message_end(lines[begin]) and "undefined reference" not in lines[begin]:
        begin = start
    out: list[str] = []
    for line in lines[begin:start + BUILD_LINKER_LINES]:
        if len(out) >= BUILD_LINKER_LINES or (out and _message_end(line) and "undefined reference" not in line):
            break
        out.append(_clip(line))
    return out


def _validate_id(kind: str, ident: str) -> None:
    if not isinstance(ident, str) or not ID_RE.match(ident):
        raise ValueError(f"bad {kind} id {ident!r}: use lowercase letters, digits, '_' or '-' (max 64)")


def _counts(check: dict[str, Any]) -> bool:
    """Whether a check's weight is in the total: judged, or not run because an earlier stage failed."""
    return check["passed"] is not None or check.get("not_run", False)


class Results:
    """One run's checks, metrics, series, timeline, logs and build log in schema order."""

    def __init__(self, scenario_id: str, title: str, variant: str = "participant", *,
                 run_id: str | None = None) -> None:
        _validate_id("scenario", scenario_id)
        self.scenario = {"id": scenario_id, "title": title, "variant": variant}
        self._run_id = str(run_id) if run_id else (os.environ.get("LAB_RUN_ID") or None)
        self._build: dict[str, Any] = {
            "ok": True, "seconds": None, "warnings": 0, "errors": [], "first_error": [], "log_tail": [],
        }
        self._run: dict[str, Any] = {}
        self._checks: list[dict[str, Any]] = []
        self._ids: set[str] = set()
        self._metrics: list[dict[str, Any]] = []
        self._series: list[dict[str, Any]] = []
        self._series_ids: set[str] = set()
        self._timeline: list[dict[str, Any]] = []
        self._windows: list[dict[str, Any]] = []
        self._logs: list[dict[str, Any]] = []
        self._baseline: list[str] | None = None
        self._void: bool = False
        self._stopped = ""
        self._unshown = 0
        self._infra: dict[str, Any] | None = None
        self._firmware: str | None = None

    def baseline(self, passed_ids: Iterable[str]) -> None:
        """Name the checks the untouched starter passes, as measured on this scenario.

        With a baseline the results also say how far the participant is beyond the starter
        (``task``), and which checks the starter passed and this firmware does not
        (``regressions``). Scores and the pass verdict do not change.
        """
        ids = list(dict.fromkeys(passed_ids))
        for ident in ids:
            _validate_id("baseline check", ident)
        self._baseline = ids

    def _admit(self, id: str, group: str, weight: int) -> None:
        _validate_id("check", id)
        if id in self._ids:
            raise ValueError(f"duplicate check id {id!r}")
        if group not in GROUPS:
            raise ValueError(f"unknown check group {group!r}; use one of {', '.join(GROUPS)}")
        if weight < 1:
            raise ValueError(f"weight must be at least 1, got {weight}")
        self._ids.add(id)

    def check(
        self,
        id: str,
        title: str,
        passed: bool | None,
        *,
        group: str = "functional",
        weight: int = 1,
        required: bool = True,
        detail: str = "",
        evidence: list[str] | None = None,
        hint: str = "",
        expected: str = "",
        actual: str = "",
        at: float | Iterable[float] | None = None,
        see: str = "",
    ) -> bool:
        """Record one check, print it in the run log, and return ``passed``.

        For a failing check, ``expected`` and ``actual`` are the first pair that disagrees,
        with units (``"350 to 500 ms"``, ``"812 ms"``); ``at`` is the virtual time in seconds of
        the failure (or the first few), which the report joins with the ``window`` it falls in;
        ``see`` names the section of the statement that defines the check's terms.

        ``passed=None`` records the check as not judged (the validator's own instrument
        failed): it counts neither for nor against score, task progress or regressions.
        """
        self._admit(id, group, weight)
        judged = None if passed is None else bool(passed)
        self._checks.append({
            "id": id,
            "title": title,
            "group": group,
            "passed": judged,
            "weight": weight,
            "required": required,
            "detail": detail,
            "evidence": [_clip(str(line)) for line in (evidence or [])[:MAX_EVIDENCE]],
            "hint": hint,
        })
        times = [] if at is None else [float(at)] if isinstance(at, (int, float)) else [float(t) for t in at]
        # Additive: a check that gives none of these has the same keys as before.
        extra = {"expected": _clip(str(expected)), "actual": _clip(str(actual)),
                 "at": [t for t in times if math.isfinite(t)][:MAX_TIMES], "see": _clip(str(see))}
        self._checks[-1].update({key: value for key, value in extra.items() if value})
        if judged is None and not self._void:
            # A run with a check nobody judged is not a verdict, whether or not the validator
            # goes on to call infrastructure_error() (which replaces this text with its own).
            self._void = True
            self._infra = {"text": f"check {id} was not judged: {detail}" if detail
                           else f"check {id} was not judged", "t": None, "events": []}
        verdict = "[NOT JUDGED]" if judged is None else ("[PASS]" if judged else "[FAIL]")
        print(f"{verdict} {title}: {detail}" if detail else f"{verdict} {title}")
        if judged is False and (expected or actual):
            print(f"       expected {expected or '(not given)'}, got {actual or '(nothing)'}")
        return judged

    def stop_after(self, stage: str, remaining: Iterable[dict[str, Any]], output_dir: Path,
                   **write: Any) -> int:
        """End the run at a red stage: write the results without the emulated run, return 1.

        ``stage`` names what failed as a participant reads it ("build", "host suite").
        ``remaining`` are the scenario's checks (``id``, ``title``, and ``group``, ``weight``,
        ``required`` where they differ from the defaults); those already recorded are skipped, so
        the whole table can be passed. Each is recorded as not run: neither passed nor failed,
        and its points stay in the total, so stopping early never raises the score.
        """
        if self._build["ok"] is not False and not any(c["passed"] is False and c["required"] for c in self._checks):
            raise ValueError(f"the {stage} did not fail: record the red build or the failed check first")
        because = f"not run because the {stage} failed"
        for row in remaining:
            if row["id"] in self._ids:
                continue
            _validate_id("check", row["id"])
            if row.get("group", "functional") not in GROUPS:
                raise ValueError(f"unknown check group {row['group']!r}; use one of {', '.join(GROUPS)}")
            self._ids.add(row["id"])
            self._checks.append({
                "id": row["id"], "title": row["title"], "group": row.get("group", "functional"), "passed": None,
                "weight": row.get("weight", 1), "required": row.get("required", True), "detail": because,
                "evidence": [], "hint": "", "not_run": True,
            })
        self._stopped = because
        print(f"[NOT RUN] {sum(1 for c in self._checks if c.get('not_run'))} checks {because}")
        return self.write(output_dir, **write)

    def not_shown(self, id: str, title: str, detail: str, *, group: str = "functional", weight: int = 1,
                  required: bool = True) -> None:
        """Record a check whose situation never came up, in a run that failed elsewhere.

        It is neither passed nor failed and its points stay in the total: one fault that ends a run early
        earns nothing for what it kept from happening, and does not look like five faults either. ``detail``
        says what did not happen. In a run without a failed check nothing explains the missing situation:
        record the check as failed there (``write()`` refuses a ``not_shown`` without a failed check).
        """
        self._admit(id, group, weight)
        self._checks.append({"id": id, "title": title, "group": group, "passed": None, "weight": weight,
                             "required": required, "detail": detail, "evidence": [], "hint": "", "not_run": True})
        self._unshown += 1
        print(f"[NOT SHOWN] {title}: {detail}")

    def not_judged(self, remaining: Iterable[dict[str, Any]], detail: str) -> None:
        """Record the checks of a table that have no result yet as not judged (the run is void)."""
        for row in remaining:
            if row["id"] not in self._ids:
                self.check(row["id"], row["title"], None, group=row.get("group", "functional"),
                           weight=row.get("weight", 1), required=row.get("required", True), detail=detail)

    def firmware(self, path: Path) -> None:
        """Name the participant's binary (the fetched ELF), so that a second void run of it is noticed."""
        self._firmware = hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def metric(
        self,
        name: str,
        value: float | int | str,
        *,
        unit: str = "",
        group: str = "functional",
        target: str = "",
    ) -> None:
        if group not in GROUPS:
            raise ValueError(f"unknown metric group {group!r}; use one of {', '.join(GROUPS)}")
        self._metrics.append({"name": name, "value": value, "unit": unit, "group": group, "target": target})

    def series(
        self,
        id: str,
        title: str,
        points: list[tuple[float, float]],
        *,
        x_label: str = "",
        y_label: str = "",
        step: bool = False,
        bands: list[dict] | None = None,
    ) -> None:
        """Record one plotted line.

        ``bands`` marks parts of the plot: ``{"from": y, "to": y, "label"}`` shades a range of
        values, ``{"x0": x, "x1": x, "name"}`` shades a stretch of the x axis, and
        ``{"y": y, "name"}`` draws a limit line. ``label`` and ``name`` are the same thing.
        """
        _validate_id("series", id)
        if id in self._series_ids:
            raise ValueError(f"duplicate series id {id!r}")
        self._series_ids.add(id)
        xy = [[float(x), float(y)] for x, y in points]
        if len(xy) > MAX_SERIES_POINTS:
            xy = [xy[i] for i in _stride(len(xy), MAX_SERIES_POINTS)]
        self._series.append({
            "id": id,
            "title": title,
            "x_label": x_label,
            "y_label": y_label,
            "step": bool(step),
            "points": xy,
            "bands": list(bands or []),
        })

    def window(self, label: str, start: float, end: float, *, checks: Iterable[str] = (),
               detail: str = "") -> None:
        """Name a stretch of virtual time in which the scenario did something to the firmware.

        The report draws the windows on one time axis, marks the timeline rows inside them, and
        under a failing check names the windows that list it in ``checks`` or that contain its
        ``at``. State only what the statement or the report may tell the participant.
        """
        start, end = float(start), float(end)
        if not (math.isfinite(start) and math.isfinite(end)) or end < start:
            raise ValueError(f"window {label!r} must have start <= end, got {start}..{end}")
        self._windows.append({"label": _clip(str(label)), "start": start, "end": end,
                              "checks": [str(c) for c in checks], "detail": _clip(str(detail))})

    def event(self, t: float, source: str, text: str, level: str = "info") -> None:
        if level not in LEVELS:
            raise ValueError(f"unknown event level {level!r}; use one of {', '.join(LEVELS)}")
        self._timeline.append({"t": float(t), "source": source, "level": level, "text": text})

    def log(self, name: str, path: Path, *, tail_lines: int = 200) -> None:
        """Attach the tail of a log file; a missing file is recorded, not raised."""
        path = Path(path)
        lines = logs.read_lines(path) if path.is_file() else []
        tail = [_clip(line) for line in lines[-tail_lines:]] if tail_lines > 0 else []
        self._logs.append({"name": name, "path": path.name, "missing": not path.is_file(), "tail": tail})

    def build(self, ok: bool, *, seconds: float | None = None, log_path: Path | None = None) -> None:
        self._build["ok"] = bool(ok)
        self._build["seconds"] = seconds
        if log_path is not None:
            lines = logs.read_lines(Path(log_path))
            self._build["warnings"] = sum(1 for line in lines if _WARNING_RE.search(line))
            errors = [line for line in lines if _is_error(line)]
            self._build["errors"] = [_clip(line) for line in errors[:BUILD_ERROR_LINES]]
            self._build["first_error"] = [] if ok else _first_error(lines)
            self._build["log_tail"] = [_clip(line) for line in lines[-BUILD_LOG_TAIL:]]
        else:
            self._build["first_error"] = []

    def _voids(self, earlier: dict[str, Any] | None) -> list[dict[str, Any]]:
        """Void runs per firmware: those the earlier document lists, and this one."""
        rows: dict[str, dict[str, Any]] = {}
        same = isinstance(earlier, dict) and isinstance(earlier.get("scenario"), dict) \
            and earlier["scenario"].get("id") == self.scenario["id"]
        listed = earlier.get("voids") if same else None
        for row in listed if isinstance(listed, list) else []:
            if (isinstance(row, dict) and isinstance(row.get("firmware"), str) and type(row.get("count")) is int
                    and 0 < row["count"] < 1_000_000):
                rows[_clip(row["firmware"])] = {"firmware": _clip(row["firmware"]), "count": row["count"],
                                                "text": _clip(str(row.get("text") or ""))}
        if self._void and self._firmware:
            before = rows.pop(self._firmware, {"count": 0})  # popped, so the newest stays last
            rows[self._firmware] = {"firmware": self._firmware, "count": before["count"] + 1,
                                    "text": _clip(self._infra["text"] if self._infra else "")}
        return list(rows.values())[-MAX_VOIDS:]

    def _findings(self, voids: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """What the instructor should look at. It never changes the verdict."""
        row = next((r for r in voids if r["firmware"] == self._firmware), None)
        if not self._void or row is None or row["count"] < VOIDS_BEFORE_FINDING:
            return []
        return [{"id": "void-repeated", "firmware": row["firmware"], "count": row["count"],
                 "text": f"The same firmware ({row['firmware'][:12]}) has ended {row['count']} runs void. A platform "
                         "fault rarely picks one firmware: look at what it does before another retry."}]

    def run_info(self, **fields: Any) -> None:
        self._run.update(fields)

    def infrastructure_error(self, text: str, *, t: float | None = None,
                             events: Iterable[str] | None = None) -> None:
        """Mark the run void: the validator's own instrument failed and could not judge it.

        A void run never passes or fails; ``write()`` returns exit code 3. ``t`` is the
        virtual time of the first bad observation and ``events`` the lines around it, if any.
        """
        self._void = True
        self._infra = {
            "text": str(text),
            "t": None if t is None else float(t),
            "events": [_clip(str(event)) for event in (events or [])],
        }

    @property
    def void(self) -> bool:
        return self._void

    def _resolved_run_id(self) -> str | None:
        if self._run_id:
            return self._run_id
        value = self._run.get("run_id")
        return str(value) if value else None

    def passed(self) -> bool:
        if self._void:
            return False
        return self._build["ok"] is not False and all(
            c["passed"] for c in self._checks if c["required"] and _counts(c)
        )

    def _verdict(self) -> str:
        if self._void:
            return "void"
        return "pass" if self.passed() else "fail"

    def _score(self) -> tuple[int, int, float]:
        judged = [c for c in self._checks if _counts(c)]
        earned = sum(c["weight"] for c in judged if c["passed"])
        possible = sum(c["weight"] for c in judged)
        percent = round(100 * earned / possible, 1) if possible else 0.0
        return earned, possible, percent

    def _task(self) -> dict[str, Any] | None:
        """Progress beyond the starter: the checks the starter does not pass, and regressions."""
        if self._baseline is None:
            return None
        starter = set(self._baseline)
        judged = [c for c in self._checks if _counts(c)]
        beyond = [c for c in judged if c["id"] not in starter]
        possible = sum(c["weight"] for c in beyond)
        earned = sum(c["weight"] for c in beyond if c["passed"])
        return {
            "baseline_ids": [i for i in self._baseline if i in self._ids],
            "unknown_baseline_ids": [i for i in self._baseline if i not in self._ids],
            "checks_passed": sum(1 for c in beyond if c["passed"]),
            "checks_total": len(beyond),
            "points_earned": earned,
            "points_possible": possible,
            "percent": round(100 * earned / possible, 1) if possible else 0.0,
            "regressions": [c["id"] for c in judged if c["id"] in starter and c["passed"] is False],
        }

    def _void_sentence(self) -> str:
        text = self._infra["text"] if self._infra else "the validator could not judge the run"
        run_id = self._resolved_run_id() or "not recorded"
        return ("The platform could not judge this run; it does not count. "
                f"Send this to the instructor: {text} (run id: {run_id}).")

    def _summary(self, earned: int, possible: int) -> str:
        if self._void:
            return self._void_sentence()
        text = f"{earned} of {possible} points"
        failed_required = sum(1 for c in self._checks if c["required"] and c["passed"] is False)
        if self._build["ok"] is False:
            text += "; build failed"
        if failed_required:
            noun = "check" if failed_required == 1 else "checks"
            text += f"; {failed_required} required {noun} failed"
        if self._stopped:
            text += f"; {sum(1 for c in self._checks if c.get('not_run')) - self._unshown} checks {self._stopped}"
        if self._unshown:
            text += f"; {self._unshown} {'check' if self._unshown == 1 else 'checks'} had nothing to judge"
        not_judged = sum(1 for c in self._checks if not _counts(c))
        if not_judged:
            noun = "check" if not_judged == 1 else "checks"
            text += f"; {not_judged} {noun} not judged"
        task = self._task()
        if task:
            text += f"; task progress {task['checks_passed']} of {task['checks_total']} checks beyond the starter"
            if task["regressions"]:
                count = len(task["regressions"])
                text += f"; {count} {'check' if count == 1 else 'checks'} the starter passed now {'fails' if count == 1 else 'fail'}"
        return text

    def _timeline_view(self) -> list[dict[str, Any]]:
        timeline = sorted(self._timeline, key=lambda e: e["t"])
        if len(timeline) <= MAX_TIMELINE:
            return timeline
        omitted = len(timeline) - TIMELINE_HEAD - TIMELINE_TAIL
        marker = {
            "t": timeline[TIMELINE_HEAD]["t"],
            "source": "labkit",
            "level": "warn",
            "text": f"{omitted} events omitted",
        }
        return timeline[:TIMELINE_HEAD] + [marker] + timeline[-TIMELINE_TAIL:]

    def to_dict(self) -> dict[str, Any]:
        earned, possible, percent = self._score()
        doc = self._document(earned, possible, percent)
        task = self._task()
        if task:
            # Additive: readers of labkit.results/1 that do not know `task` are unaffected.
            doc["task"] = task
            starter = set(task["baseline_ids"])
            for check in doc["checks"]:
                check["in_starter"] = check["id"] in starter
        return doc

    def _document(self, earned: int, possible: int, percent: float) -> dict[str, Any]:
        doc = {
            "schema": SCHEMA,
            "scenario": dict(self.scenario),
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "passed": self.passed(),
            "void": self._void,
            "verdict": self._verdict(),
            "score": {"earned": earned, "possible": possible, "percent": percent},
            "summary": self._summary(earned, possible),
            "build": {
                "ok": self._build["ok"],
                "seconds": self._build["seconds"],
                "warnings": self._build["warnings"],
                "errors": list(self._build["errors"]),
                "first_error": list(self._build["first_error"]),
                "log_tail": list(self._build["log_tail"]),
            },
            "run": dict(self._run),
            "checks": [dict(c, evidence=list(c["evidence"])) for c in self._checks],
            "metrics": [dict(m) for m in self._metrics],
            "series": [dict(s, points=[list(p) for p in s["points"]], bands=[dict(b) for b in s["bands"]])
                       for s in self._series],
            "timeline": self._timeline_view(),
            "logs": [dict(log, tail=list(log["tail"])) for log in self._logs],
        }
        if self._windows:
            doc["windows"] = [dict(w, checks=list(w["checks"]))
                              for w in sorted(self._windows, key=lambda w: (w["start"], w["end"]))[:MAX_WINDOWS]]
        if self._infra is not None:
            doc["infrastructure_error"] = {
                "text": self._infra["text"],
                "t": self._infra["t"],
                "events": list(self._infra["events"]),
            }
        run_id = self._resolved_run_id()
        if run_id is not None:
            doc["run_id"] = run_id
        if self._firmware is not None:
            doc["firmware"] = {"sha256": self._firmware}
        return doc

    def write(self, output_dir: Path, *, report: bool = True, previous: Path | None = None) -> int:
        """Write results.json (and report.html), print the LAB_RESULT line, return the exit code.

        ``previous`` (default: the path in ``LAB_PREVIOUS_RESULTS``) is the results.json of the
        participant's earlier run. It adds the ``previous`` block and never changes the verdict.
        """
        if self._unshown and not self._void and not any(c["passed"] is False and c["required"] for c in self._checks):
            raise ValueError("a check had nothing to judge and none failed: record it as failed")
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        doc = self.to_dict()
        # Read before results.json is written: the earlier run may have used the same directory.
        earlier = previous or os.environ.get("LAB_PREVIOUS_RESULTS")
        old = None
        if earlier:
            from . import compare as compare_module  # lazy, so `python3 -m labkit.compare` stays quiet

            old, reason = compare_module.load(earlier)
            doc["previous"] = ({"comparable": False, "reason": reason} if old is None
                               else compare_module.compare(old, doc))
            print("\n".join(compare_module.lines(doc["previous"])))
        voids = self._voids(old)
        if voids:
            doc["voids"] = voids
        findings = self._findings(voids)
        if findings:
            doc["findings"] = findings
            print("\n".join(f"FINDING {f['id']}: {f['text']}" for f in findings))
        (output_dir / "results.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        if report:
            from . import report as report_module  # report imports GROUPS from this module

            (output_dir / "report.html").write_text(report_module.render(doc), encoding="utf-8")
        passed_checks = sum(1 for c in self._checks if c["passed"] is True)
        judged_checks = sum(1 for c in self._checks if _counts(c))
        task = doc.get("task")
        if task and task["unknown_baseline_ids"]:
            print(f"labkit: baseline names checks this run does not have: {', '.join(task['unknown_baseline_ids'])}")
        print(
            f"LAB_RESULT scenario={self.scenario['id']} variant={self.scenario['variant']} "
            f"passed={int(doc['passed'])} score={doc['score']['earned']}/{doc['score']['possible']} "
            f"checks={passed_checks}/{judged_checks}"
            + (f" task={task['checks_passed']}/{task['checks_total']}" if task else "")
            + f" verdict={doc['verdict']}"
        )
        if self._void:
            return 3
        return 0 if doc["passed"] else 1
