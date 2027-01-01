#!/usr/bin/env python3
"""Render a results document as one self-contained HTML report.

    python3 -m labkit.report /workspace/output

reads ``/workspace/output/results.json`` and writes ``report.html`` next to it.
The output needs no network: styles are inline and charts are inline SVG.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

from .results import GROUPS

CHART_WIDTH = 640
CHART_HEIGHT = 220
PLOT_LEFT = 56
PLOT_TOP = 12
PLOT_RIGHT = 628
PLOT_BOTTOM = 186
TICKS = 5
SVG_NS = "http://www.w3.org/2000/svg"
MISSING_FILE = "(file missing)"
SPLIT_DETAIL_OVER = 160
WINDOW_ROW = 22
WINDOW_LEFT = 200
SHORTLY = 0.5

CSS = """
:root {
  --bg: #f6f7f9; --panel: #ffffff; --ink: #1d2330; --muted: #5b6472; --line: #d9dde4;
  --pass: #1a7f43; --pass-soft: #e3f4e9; --fail: #b42318; --fail-soft: #fde8e6;
  --warn: #8a5a00; --accent: #2457c5;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #12151b; --panel: #1b2029; --ink: #e6e9ef; --muted: #9aa3b2; --line: #2e3542;
    --pass: #5fd68d; --pass-soft: #16321f; --fail: #ff8a80; --fail-soft: #3a1a17;
    --warn: #ffcf70; --accent: #8fb3ff;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.5 system-ui, -apple-system, Segoe UI, sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 28px 20px 60px; }
h1 { font-size: clamp(24px, 4vw, 34px); margin: 4px 0 12px; }
h2 { font-size: 20px; margin: 32px 0 10px; border-bottom: 1px solid var(--line); padding-bottom: 6px; }
h3 { font-size: 15px; margin: 18px 0 8px; }
.bar { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.badge { border: 1px solid var(--line); border-radius: 999px; padding: 2px 10px; color: var(--muted); }
.verdict { font-size: 44px; font-weight: 800; letter-spacing: 2px; }
.verdict.pass { color: var(--pass); }
.verdict.fail { color: var(--fail); }
.verdict.void { color: var(--warn); }
.void-note { background: var(--panel); border: 1px solid var(--warn); border-radius: 8px;
  padding: 10px 12px; margin: 10px 0; font-weight: 600; }
.meta { color: var(--muted); font-size: 13px; }
.track { flex: 1 1 240px; min-width: 160px; height: 14px; background: var(--line);
  border-radius: 7px; overflow: hidden; }
.fill { display: block; height: 100%; background: var(--accent); }
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 14px; }
.panel.failed { border-color: var(--fail); }
.panel ul { margin: 8px 0; padding-left: 20px; }
pre { margin: 8px 0 0; padding: 10px; overflow-x: auto; background: var(--bg);
  border: 1px solid var(--line); border-radius: 6px; font-size: 13px; white-space: pre-wrap; }
.check { background: var(--panel); border: 1px solid var(--line); border-left-width: 4px;
  border-radius: 6px; padding: 10px 12px; margin: 8px 0; }
.check.pass { border-left-color: var(--pass); }
.check.fail { border-left-color: var(--fail); }
.check.not-judged { border-left-color: var(--muted); }
.pill { display: inline-block; font-weight: 700; font-size: 12px; padding: 1px 8px;
  border-radius: 4px; margin-right: 8px; }
.pill.pass { color: var(--pass); background: var(--pass-soft); }
.pill.fail { color: var(--fail); background: var(--fail-soft); }
.pill.not-judged { color: var(--muted); background: var(--line); }
.pill.warn { color: var(--warn); }
.detail, .hint { margin: 4px 0 0; }
.hint { color: var(--warn); }
details summary { cursor: pointer; color: var(--muted); margin-top: 6px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; background: var(--panel); }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line);
  vertical-align: top; }
th { color: var(--muted); font-weight: 600; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.lvl-warn { color: var(--warn); }
.lvl-error { color: var(--fail); font-weight: 700; }
.chart { background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
  padding: 12px; margin: 12px 0; overflow-x: auto; }
.chart svg { width: 100%; min-width: 320px; height: auto; }
.chart .axis { stroke: var(--muted); fill: var(--muted); font-size: 11px; }
.chart .line { fill: none; stroke: var(--accent); stroke-width: 2; }
.chart .band { fill: var(--pass); opacity: 0.18; }
.chart .band-label { fill: var(--muted); font-size: 11px; }
.chart .window { fill: var(--warn); opacity: 0.16; }
.chart .window.hit { fill: var(--fail); opacity: 0.35; }
.chart .limit { stroke: var(--fail); stroke-width: 1; stroke-dasharray: 5 4; }
.chart .failure { stroke: var(--fail); stroke-width: 1.5; }
.gap { display: grid; grid-template-columns: max-content 1fr; gap: 2px 12px; margin: 6px 0 0; }
.gap dt { color: var(--muted); }
.gap dd { margin: 0; font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px;
  overflow-wrap: anywhere; }
ul.detail { padding-left: 20px; }
.start { border-left: 4px solid var(--fail); }
.changes li.broken { color: var(--fail); font-weight: 600; }
.changes li.fixed { color: var(--pass); }
tr.in-window td:first-child { box-shadow: inset 3px 0 0 var(--warn); }
footer { margin-top: 40px; color: var(--muted); font-size: 12px; }
"""


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _num(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number == number else 0.0  # NaN -> 0


def _run_id(doc: dict[str, Any]) -> str:
    value = doc.get("run_id")
    if not value:
        value = (doc.get("run") or {}).get("run_id")
    if not value:
        value = (doc.get("infrastructure_error") or {}).get("run_id")
    return str(value) if value else "not recorded"


def _void_note(doc: dict[str, Any]) -> str:
    infra = doc.get("infrastructure_error") or {}
    text = str(infra.get("text") or "the validator could not judge the run")
    return ("The platform could not judge this run; it does not count. "
            f"Send this to the instructor: {text} (run id: {_run_id(doc)}).")


def _header(doc: dict[str, Any]) -> str:
    scenario = doc.get("scenario") or {}
    passed = bool(doc.get("passed"))
    void = doc.get("void") is True or doc.get("verdict") == "void"
    score = doc.get("score") or {}
    percent = min(100.0, max(0.0, _num(score.get("percent"))))
    if void:
        verdict = '<div class="verdict void">VOID</div>'
    else:
        verdict = (
            '<div class="verdict pass">PASS</div>' if passed else '<div class="verdict fail">FAIL</div>'
        )
    summary = doc.get("summary", "")
    if void:
        note_text = _void_note(doc)
        note = f'<p class="void-note">{_esc(note_text)}</p>'
        note += "".join(f'<p class="void-note">{_esc(f.get("text", ""))}</p>'
                        for f in doc.get("findings") or [] if isinstance(f, dict))
        summary_html = "" if summary == note_text else f'<p class="meta">{_esc(summary)}</p>'
    else:
        note = ""
        summary_html = f'<p class="meta">{_esc(summary)}</p>'
    return (
        "<header>"
        f'<div class="bar"><span class="badge">variant: {_esc(scenario.get("variant", "participant"))}</span>'
        f'<span class="meta">scenario: {_esc(scenario.get("id", ""))}</span></div>'
        f"<h1>{_esc(scenario.get('title', ''))}</h1>"
        f"{verdict}"
        f"{note}"
        '<div class="bar">'
        f'<span class="meta">{_esc(score.get("earned", 0))} of {_esc(score.get("possible", 0))} points '
        f'({_esc(score.get("percent", 0))}%)</span>'
        f'<span class="track"><span class="fill" style="width:{percent:.1f}%"></span></span>'
        "</div>"
        f"{_task_bar(doc)}"
        f"{summary_html}"
        f'<p class="meta">Generated {_esc(doc.get("generated_at", ""))}</p>'
        "</header>"
    )


def _task_bar(doc: dict[str, Any]) -> str:
    """Progress beyond the starter, when the scenario gave a baseline."""
    task = doc.get("task")
    if not isinstance(task, dict):
        return ""
    percent = min(100.0, max(0.0, _num(task.get("percent"))))
    line = (
        '<div class="bar">'
        f'<span class="meta">Your task: {_esc(task.get("checks_passed", 0))} of '
        f'{_esc(task.get("checks_total", 0))} checks beyond the starter '
        f'({_esc(task.get("points_earned", 0))} of {_esc(task.get("points_possible", 0))} points)</span>'
        f'<span class="track"><span class="fill" style="width:{percent:.1f}%"></span></span>'
        "</div>"
    )
    regressions = task.get("regressions") or []
    if regressions:
        names = ", ".join(_esc(name) for name in regressions)
        line += f'<p class="hint">Passed in the starter, fails now: {names}</p>'
    return line


def _build_panel(doc: dict[str, Any]) -> str:
    build = doc.get("build") or {}
    if build.get("ok") is not False:
        return ""
    first_lines = [str(line) for line in (build.get("first_error") or [])]
    first = ""
    if first_lines:
        first = "<h3>The first error</h3><pre>" + "\n".join(_esc(line) for line in first_lines) + "</pre>"
    errors = [f"<li>{_esc(line)}</li>" for line in build.get("errors") or [] if str(line) not in first_lines]
    listing = f"<ul>{''.join(errors)}</ul>" if errors else ""
    tail = "<br>".join(_esc(line) for line in (build.get("log_tail") or []))
    return (f'<section><h2>Build failed</h2><div class="panel failed">{first}{listing}'
            f'<pre>{tail}</pre></div></section>')


def _seconds(value: Any) -> str:
    return f"{_num(value):.3f}".rstrip("0").rstrip(".") + " s"


def _windows(doc: dict[str, Any]) -> list[dict[str, Any]]:
    windows = doc.get("windows")
    return [w for w in windows if isinstance(w, dict)] if isinstance(windows, list) else []


def _inside(window: dict[str, Any], t: Any) -> bool:
    return _num(window.get("start")) <= _num(t) <= _num(window.get("end"))


def _windows_of(check: dict[str, Any], windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Windows that contain a failure time of the check, else those that name the check."""
    times = check.get("at") or []
    holding = [w for w in windows if any(_inside(w, t) for t in times)]
    return holding or [w for w in windows if check.get("id") in (w.get("checks") or [])]


def _detail(text: str) -> str:
    """A detail line; a long "a; b; c" becomes a list, one finding per line."""
    parts = [part for part in text.split("; ") if part.strip()]
    if len(text) > SPLIT_DETAIL_OVER and len(parts) > 1:
        return f'<ul class="detail">{"".join(f"<li>{_esc(part)}</li>" for part in parts)}</ul>'
    return f'<p class="detail">{_esc(text)}</p>'


def _why(check: dict[str, Any], windows: list[dict[str, Any]]) -> str:
    """Expected and actual value, when it happened, and where the statement defines it."""
    rows = [("Expected", check.get("expected")), ("Got", check.get("actual"))]
    times = check.get("at") or []
    if times:
        rows.append(("When", ", ".join(_seconds(t) for t in times)))
    during = _windows_of(check, windows)
    if during:
        rows.append(("During" if times else "Tested in", "; ".join(
            f"{w.get('label', '')} ({_seconds(w.get('start'))} to {_seconds(w.get('end'))})" for w in during)))
    if times:
        # A fault often shows only after its window closed: name the last one that began before.
        first = min(_num(t) for t in times)
        begun = [w for w in windows if _num(w.get("start")) <= first]
        last = max(begun, key=lambda w: _num(w.get("start")), default=None)
        if last is not None and last not in during:
            rows.append(("Shortly after" if first - _num(last.get("end")) <= SHORTLY else "Last window before",
                         f"{last.get('label', '')} ({_seconds(last.get('start'))} to {_seconds(last.get('end'))})"))
    rows.append(("Statement", check.get("see")))
    body = "".join(f"<dt>{name}</dt><dd>{_esc(value)}</dd>" for name, value in rows if value)
    return f'<dl class="gap">{body}</dl>' if body else ""


def _start_here(doc: dict[str, Any]) -> str:
    """The first failing required check: one thing to work on, above the full list."""
    failed = [c for c in doc.get("checks") or [] if c.get("passed") is False and c.get("required", True)]
    if not failed or (doc.get("build") or {}).get("ok") is False:
        return ""
    first = failed[0]
    more = f'<p class="meta">{len(failed) - 1} more failing below.</p>' if len(failed) > 1 else ""
    hint = f'<p class="hint">Hint: {_esc(first["hint"])}</p>' if first.get("hint") else ""
    return ('<section><h2>Start here</h2><div class="panel start">'
            f'<strong>{_esc(first.get("title", ""))}</strong>'
            f'{_detail(str(first.get("detail") or ""))}{_why(first, _windows(doc))}{hint}{more}</div></section>')


def _changes_section(doc: dict[str, Any]) -> str:
    """What changed since the participant's earlier run, when the validator was given one."""
    diff = doc.get("previous")
    if not isinstance(diff, dict):
        return ""
    if not diff.get("comparable"):
        body = f'<p class="meta">No comparison: {_esc(diff.get("reason", ""))}.</p>'
        return f'<section><h2>Since your earlier run</h2><div class="panel">{body}</div></section>'
    items = [f'<li class="fixed">Fixed: {_esc(c.get("title"))}</li>' for c in diff.get("fixed") or []]
    items += [f'<li class="broken">Broken, passed before: {_esc(c.get("title"))}</li>'
              for c in diff.get("broken") or []]
    for c in diff.get("still_failing") or []:
        if c.get("message_changed"):
            items.append(f'<li>Still failing, with a different message: {_esc(c.get("title"))}'
                         f'<br><span class="meta">before: {_esc(c.get("was"))}</span></li>')
        else:
            items.append(f'<li>Still failing, same message: {_esc(c.get("title"))}</li>')
    listing = f"<ul>{''.join(items)}</ul>" if items else '<p class="meta">No check changed.</p>'
    metrics = "".join(
        f'<tr><td>{_esc(m.get("name"))}</td><td class="num">{_num(m.get("from")):g}</td>'
        f'<td class="num">{_num(m.get("to")):g} {_esc(m.get("unit"))}</td><td>{_esc(m.get("target"))}</td></tr>'
        for m in diff.get("metrics") or [])
    table = ('<div class="table-wrap"><table><tr><th>Metric</th><th>Before</th><th>Now</th><th>Target</th></tr>'
             f"{metrics}</table></div>" if metrics else "")
    draws = diff.get("draw_changed") or []
    note = (f'<p class="meta">The two runs had different draws ({_esc(", ".join(map(str, draws)))}): a changed '
            "number may come from the plant, not from your change.</p>" if draws else "")
    return ('<section><h2>Since your earlier run</h2><div class="panel changes">'
            f"{listing}{table}{note}</div></section>")


def _check(check: dict[str, Any], windows: list[dict[str, Any]] | None = None) -> str:
    judged = check.get("passed")
    if judged is None:
        state = "not-judged"
        label = "not run" if check.get("not_run") else "not judged"
    elif judged:
        state = "pass"
        label = "PASS"
    else:
        state = "fail"
        label = "FAIL"
    parts = [
        f'<div class="check {state}">',
        f'<span class="pill {state}">{label}</span>',
        f'<strong>{_esc(check.get("title", ""))}</strong>',
    ]
    tags = []
    if check.get("weight", 1) != 1:
        tags.append(f"weight {_esc(check.get('weight'))}")
    if not check.get("required", True):
        tags.append("optional")
    if check.get("in_starter"):
        if judged is None:
            tags.append("passes in the starter")
        else:
            tags.append("passes in the starter" if judged else "passed in the starter")
    if tags:
        parts.append(f' <span class="meta">({", ".join(tags)})</span>')
    if check.get("detail"):
        detail = _detail(str(check["detail"]))
        if judged and detail.startswith("<ul"):  # a pass needs no reading; keep it one click away
            count = detail.count("<li>")
            detail = f"<details><summary>Details ({count})</summary>{detail}</details>"
        parts.append(detail)
    if judged is False:
        parts.append(_why(check, windows or []))
    if judged is False and check.get("hint"):
        parts.append(f'<p class="hint">Hint: {_esc(check["hint"])}</p>')
    evidence = check.get("evidence") or []
    if evidence:
        items = "".join(f"<li><code>{_esc(line)}</code></li>" for line in evidence)
        parts.append(f"<details><summary>Evidence ({len(evidence)})</summary><ul>{items}</ul></details>")
    parts.append("</div>")
    return "".join(parts)


def _checks_section(doc: dict[str, Any]) -> str:
    checks = doc.get("checks") or []
    if not checks:
        return ""
    out = ["<section><h2>Checks</h2>"]
    for group in GROUPS:
        members = [c for c in checks if c.get("group", "functional") == group]
        if not members:
            continue
        out.append(f"<h3>{_esc(group)}</h3>")
        out.extend(_check(c, _windows(doc)) for c in members)
    out.append("</section>")
    return "".join(out)


def _metrics_section(doc: dict[str, Any]) -> str:
    metrics = doc.get("metrics") or []
    if not metrics:
        return ""
    rows = "".join(
        "<tr>"
        f"<td>{_esc(m.get('name', ''))}</td>"
        f'<td class="num">{_esc(m.get("value", ""))}{" " + _esc(m["unit"]) if m.get("unit") else ""}</td>'
        f"<td>{_esc(m.get('target', ''))}</td>"
        f"<td>{_esc(m.get('group', ''))}</td>"
        "</tr>"
        for m in metrics
    )
    head = "<tr><th>Metric</th><th>Value</th><th>Target</th><th>Group</th></tr>"
    return (
        '<section><h2>Metrics</h2><div class="table-wrap"><table>'
        f"{head}{rows}</table></div></section>"
    )


def _tick(value: float) -> str:
    return f"{value:.4g}"


def _bands(series: dict[str, Any]) -> tuple[list[tuple[float, float, str]], ...]:
    """``(value ranges, x windows, limits)`` of a series, each as ``(low, high, label)``.

    Until 1.3.0 only ``from``/``to`` was read, and drawn along the x axis: HALO's windows
    (``x0``/``x1``) and limits (``y``) never showed.
    """
    values, windows, limits = [], [], []
    for band in series.get("bands") or []:
        label = str(band.get("label") or band.get("name") or "")
        for into, low, high in ((values, "from", "to"), (windows, "x0", "x1"), (limits, "y", "y")):
            if band.get(low) is not None and band.get(high) is not None:
                a, b = sorted((_num(band[low]), _num(band[high])))
                into.append((a, b, label))
    return values, windows, limits


def _chart(series: dict[str, Any]) -> str:
    points = [(_num(x), _num(y)) for x, y in series.get("points") or []]
    ranges, windows, limits = _bands(series)
    ys = [y for _, y in points] + [y for low, high, _ in ranges + limits for y in (low, high)]
    xs = [x for x, _ in points] or [x for low, high, _ in windows for x in (low, high)]
    x0, x1 = (min(xs), max(xs)) if xs else (0.0, 1.0)
    y0, y1 = (min(ys), max(ys)) if ys else (0.0, 1.0)
    if x1 == x0:
        x1 = x0 + 1.0
    if y1 == y0:
        y0, y1 = y0 - 1.0, y1 + 1.0
    else:
        pad = (y1 - y0) * 0.05
        y0, y1 = y0 - pad, y1 + pad
    plot_w = PLOT_RIGHT - PLOT_LEFT
    plot_h = PLOT_BOTTOM - PLOT_TOP

    def sx(x: float) -> float:
        return PLOT_LEFT + (x - x0) / (x1 - x0) * plot_w

    def sy(y: float) -> float:
        return PLOT_BOTTOM - (y - y0) / (y1 - y0) * plot_h

    parts = [
        f'<figure class="chart"><figcaption><strong>{_esc(series.get("title", ""))}</strong></figcaption>',
        f'<svg viewBox="0 0 {CHART_WIDTH} {CHART_HEIGHT}" xmlns="{SVG_NS}" '
        f'role="img" aria-label="{_esc(series.get("title", ""))}">',
    ]
    for low, high, label in ranges:
        top, bottom = sy(high), sy(low)
        parts.append(f'<rect class="band" x="{PLOT_LEFT}" y="{top:.1f}" width="{plot_w}" '
                     f'height="{max(bottom - top, 0.5):.1f}"/>')
        parts.append(f'<text class="band-label" x="{PLOT_LEFT + 4}" y="{top + 12:.1f}">{_esc(label)}</text>')
    label_end = float(PLOT_LEFT)
    for low, high, label in windows:
        left, right = (min(max(sx(x), PLOT_LEFT), PLOT_RIGHT) for x in (low, high))
        if high < x0 or low > x1:
            continue
        parts.append(f'<rect class="window" x="{left:.1f}" y="{PLOT_TOP}" '
                     f'width="{max(right - left, 1.5):.1f}" height="{plot_h}">'
                     f"<title>{_esc(label)}: {_tick(low)} to {_tick(high)}</title></rect>")
        if left >= label_end:  # a crowded label is left to the tooltip
            parts.append(f'<text class="band-label" x="{left + 2:.1f}" y="{PLOT_TOP + 10}">{_esc(label)}</text>')
            label_end = left + 8 + 6 * len(label)
    for i, (value, _, label) in enumerate(limits):
        y = sy(value)
        # Alternate ends, so the labels of two close limits do not overprint.
        side = (f'x="{PLOT_RIGHT}" y="{y - 3:.1f}" text-anchor="end"' if i % 2 == 0
                else f'x="{PLOT_LEFT + 4}" y="{y - 3:.1f}"')
        parts.append(f'<line class="limit" x1="{PLOT_LEFT}" y1="{y:.1f}" x2="{PLOT_RIGHT}" y2="{y:.1f}"/>')
        parts.append(f'<text class="band-label" {side}>{_esc(label)}</text>')
    # Axis lines and 5 ticks per axis.
    parts.append(f'<line class="axis" x1="{PLOT_LEFT}" y1="{PLOT_BOTTOM}" x2="{PLOT_RIGHT}" y2="{PLOT_BOTTOM}"/>')
    parts.append(f'<line class="axis" x1="{PLOT_LEFT}" y1="{PLOT_TOP}" x2="{PLOT_LEFT}" y2="{PLOT_BOTTOM}"/>')
    for i in range(TICKS):
        frac = i / (TICKS - 1)
        x = PLOT_LEFT + frac * plot_w
        y = PLOT_BOTTOM - frac * plot_h
        value_x = x0 + frac * (x1 - x0)
        value_y = y0 + frac * (y1 - y0)
        parts.append(f'<text class="axis" x="{x:.1f}" y="{PLOT_BOTTOM + 16}" text-anchor="middle">{_tick(value_x)}</text>')
        parts.append(f'<text class="axis" x="{PLOT_LEFT - 6}" y="{y + 4:.1f}" text-anchor="end">{_tick(value_y)}</text>')
    if series.get("x_label"):
        parts.append(
            f'<text class="axis" x="{(PLOT_LEFT + PLOT_RIGHT) / 2:.1f}" y="{CHART_HEIGHT - 4}" '
            f'text-anchor="middle">{_esc(series["x_label"])}</text>'
        )
    if series.get("y_label"):
        parts.append(f'<text class="axis" x="4" y="{PLOT_TOP + 4}" transform="rotate(90 4 {PLOT_TOP + 4})">'
                     f'{_esc(series["y_label"])}</text>')
    if points:
        coords = [(sx(x), sy(y)) for x, y in points]
        if series.get("step") and len(coords) > 1:
            commands = [f"M{coords[0][0]:.1f},{coords[0][1]:.1f}"]
            for (_, prev_y), (x, y) in zip(coords, coords[1:]):
                commands.append(f"H{x:.1f}V{y:.1f}")
            parts.append(f'<path class="line" d="{" ".join(commands)}"/>')
        else:
            listed = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
            parts.append(f'<polyline class="line" points="{listed}"/>')
    parts.append("</svg></figure>")
    return "".join(parts)


def _series_section(doc: dict[str, Any]) -> str:
    series = doc.get("series") or []
    if not series:
        return ""
    return "<section><h2>Series</h2>" + "".join(_chart(s) for s in series) + "</section>"


def _windows_section(doc: dict[str, Any]) -> str:
    """Every window as a bar on one time axis, red where a failing check points, with failure times."""
    windows = _windows(doc)
    if not windows:
        return ""
    failed = [c for c in doc.get("checks") or [] if c.get("passed") is False]
    hit = [id(w) for c in failed for w in _windows_of(c, windows)]
    times = sorted({_num(t) for c in failed for t in c.get("at") or []})
    end = max([_num(w.get("end")) for w in windows] + times
              + [_num((doc.get("run") or {}).get("virtual_seconds"))]) or 1.0
    height = PLOT_TOP + WINDOW_ROW * len(windows) + 24
    base = height - 24

    def sx(t: float) -> float:
        return WINDOW_LEFT + min(max(t / end, 0.0), 1.0) * (PLOT_RIGHT - WINDOW_LEFT)

    parts = [f'<figure class="chart"><svg viewBox="0 0 {CHART_WIDTH} {height}" xmlns="{SVG_NS}" '
             'role="img" aria-label="Windows on the virtual time axis">']
    for i, window in enumerate(windows):
        y = PLOT_TOP + i * WINDOW_ROW
        left, right = sx(_num(window.get("start"))), sx(_num(window.get("end")))
        label = str(window.get("label", ""))
        short = label if len(label) <= 32 else label[:31] + "\u2026"
        parts.append(f'<text class="band-label" x="4" y="{y + 14}">{_esc(short)}</text>')
        parts.append(f'<rect class="window{" hit" if id(window) in hit else ""}" x="{left:.1f}" y="{y + 2}" '
                     f'width="{max(right - left, 2):.1f}" height="{WINDOW_ROW - 6}"><title>{_esc(label)}: '
                     f'{_seconds(window.get("start"))} to {_seconds(window.get("end"))}. '
                     f'{_esc(window.get("detail"))}</title></rect>')
    for t in times:
        parts.append(f'<line class="failure" x1="{sx(t):.1f}" y1="{PLOT_TOP}" x2="{sx(t):.1f}" y2="{base}">'
                     f"<title>failure at {_seconds(t)}</title></line>")
    parts.append(f'<line class="axis" x1="{WINDOW_LEFT}" y1="{base}" x2="{PLOT_RIGHT}" y2="{base}"/>')
    for i in range(TICKS):
        t = end * i / (TICKS - 1)
        parts.append(f'<text class="axis" x="{sx(t):.1f}" y="{base + 16}" text-anchor="middle">{_tick(t)}</text>')
    parts.append("</svg><figcaption class=\"meta\">Virtual time in seconds. Red bar: a failing check points at "
                 "this window. Red line: time of a failure.</figcaption></figure>")
    return "<section><h2>What the scenario did, and when</h2>" + "".join(parts) + "</section>"


def _timeline_section(doc: dict[str, Any]) -> str:
    timeline = doc.get("timeline") or []
    if not timeline:
        return ""
    windows = _windows(doc)

    def names(event: dict[str, Any]) -> str:
        return ", ".join(str(w.get("label", "")) for w in windows if _inside(w, event.get("t")))

    column = "<th>Window</th>" if windows else ""
    rows = "".join(
        ('<tr class="in-window">' if windows and names(e) else "<tr>") +
        f'<td class="num">{_num(e.get("t")):.3f}</td>'
        f"<td>{_esc(e.get('source', ''))}</td>"
        f'<td class="lvl-{_esc(e.get("level", "info"))}">{_esc(e.get("level", "info"))}</td>'
        f"<td>{_esc(e.get('text', ''))}</td>"
        + (f"<td>{_esc(names(e))}</td>" if windows else "") + "</tr>"
        for e in timeline
    )
    head = f"<tr><th>t (s)</th><th>Source</th><th>Level</th><th>Text</th>{column}</tr>"
    return (
        '<section><h2>Timeline</h2><div class="table-wrap"><table>'
        f"{head}{rows}</table></div></section>"
    )


def _logs_section(doc: dict[str, Any]) -> str:
    logs = doc.get("logs") or []
    if not logs:
        return ""
    out = ["<section><h2>Logs</h2>"]
    for log in logs:
        body = MISSING_FILE if log.get("missing") else "\n".join(_esc(line) for line in log.get("tail") or [])
        out.append(
            f"<details><summary>{_esc(log.get('name', ''))} "
            f'<span class="meta">({_esc(log.get("path", ""))})</span></summary>'
            f"<pre>{body}</pre></details>"
        )
    out.append("</section>")
    return "".join(out)


def render(results: dict[str, Any]) -> str:
    """Full HTML document for one results dictionary."""
    scenario = results.get("scenario") or {}
    title = f"Lab report: {scenario.get('title', '')}"
    body = "".join([
        _header(results),
        _build_panel(results),
        _start_here(results),
        _changes_section(results),
        _checks_section(results),
        _metrics_section(results),
        _windows_section(results),
        _series_section(results),
        _timeline_section(results),
        _logs_section(results),
    ])
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_esc(title)}</title><style>{CSS}</style></head>"
        f"<body><main>{body}<footer>Generated by labkit from results.json.</footer></main></body></html>\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Render OUTPUT_DIR/results.json as report.html.")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--previous", type=Path, help="results.json of an earlier run to compare with")
    args = parser.parse_args()
    output = args.output_dir
    source = output / "results.json"
    if not source.is_file():
        sys.stderr.write(f"labkit.report: no results.json in {output}\n")
        return 1
    doc = json.loads(source.read_text(encoding="utf-8"))
    if args.previous:
        from . import compare

        old, reason = compare.load(args.previous)
        doc["previous"] = ({"comparable": False, "reason": reason} if old is None else compare.compare(old, doc))
    (output / "report.html").write_text(render(doc), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
