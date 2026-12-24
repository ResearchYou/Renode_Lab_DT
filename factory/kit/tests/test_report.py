from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from labkit import Results
from labkit.report import render

KIT_DIR = Path(__file__).resolve().parents[1]


def minimal(**extra: object) -> dict:
    doc = {
        "scenario": {"id": "demo", "title": "Demo", "variant": "participant"},
        "passed": False,
        "checks": [],
    }
    doc.update(extra)
    return doc


def test_report_is_self_contained_and_escapes_text() -> None:
    doc = minimal(checks=[{
        "id": "xss", "title": "No <b>injection</b>", "group": "security", "passed": False,
        "weight": 1, "required": True, "detail": "<script>alert(1)</script>", "evidence": [], "hint": "",
    }])

    page = render(doc)

    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;b&gt;injection&lt;/b&gt;" in page
    assert "http://" not in page
    assert "https://" not in page
    assert "<script" not in page
    assert page.startswith("<!doctype html>")


def test_report_draws_polyline_and_step_path() -> None:
    doc = minimal(
        series=[
            {"id": "level", "title": "Tank level", "x_label": "s", "y_label": "cm", "step": False,
             "points": [[0.0, 10.0], [1.0, 20.0]], "bands": [{"from": 15, "to": 25, "label": "target"}]},
            {"id": "pump", "title": "Pump", "step": True,
             "points": [[0.0, 0.0], [1.0, 1.0], [2.0, 0.0]], "bands": []},
        ],
    )

    page = render(doc)

    assert '<polyline class="line"' in page
    assert '<path class="line" d="M' in page
    assert page.count('viewBox="0 0 640 220"') == 2
    assert '<rect class="band"' in page
    assert ">target</text>" in page


def test_report_renders_minimal_document() -> None:
    page = render(minimal(passed=True, score={"earned": 0, "possible": 0, "percent": 0.0}))

    assert "Demo" in page
    assert "PASS" in page
    assert "variant: participant" in page
    assert "prefers-color-scheme: dark" in page
    assert "max-width: 960px" in page
    assert "Checks" not in page


def test_report_shows_build_failure_panel() -> None:
    doc = minimal(
        build={"ok": False, "errors": ["main.c:3:1: error: expected ';'"], "log_tail": ["--- 0> main.c"]},
        checks=[{
            "id": "boot", "title": "Boots", "group": "functional", "passed": False,
            "weight": 1, "required": True, "detail": "", "evidence": ["plc: no boot"],
            "hint": "Compile first.",
        }],
    )

    page = render(doc)

    assert "Build failed" in page
    assert "error: expected &#x27;;&#x27;" in page or "error: expected &quot;;&quot;" in page
    assert "Hint: Compile first." in page
    assert "Evidence (1)" in page


def test_report_cli_writes_file_and_fails_without_results(tmp_path: Path) -> None:
    missing = subprocess.run(
        [sys.executable, "-m", "labkit.report", str(tmp_path)], cwd=KIT_DIR, capture_output=True, text=True,
    )
    assert missing.returncode == 1
    assert "labkit.report: no results.json in" in missing.stderr

    (tmp_path / "results.json").write_text('{"scenario": {"title": "Demo"}, "passed": true, "checks": []}')
    done = subprocess.run(
        [sys.executable, "-m", "labkit.report", str(tmp_path)], cwd=KIT_DIR, capture_output=True, text=True,
    )
    assert done.returncode == 0
    assert "Demo" in (tmp_path / "report.html").read_text()

def test_report_shows_task_progress_and_regressions() -> None:
    results = Results("demo", "Demo")
    results.check("boot", "Boots", False)
    results.check("build", "Builds", True)
    results.check("crc", "CRC", True)
    results.baseline(["boot", "build"])

    html = render(results.to_dict())

    assert "Your task: 1 of 1 checks beyond the starter" in html
    assert "Passed in the starter, fails now: boot" in html
    assert "(passes in the starter)" in html and "(passed in the starter)" in html


def test_report_shows_not_judged_beside_passed_and_failed() -> None:
    doc = minimal(checks=[
        {"id": "a", "title": "Passed check", "group": "functional", "passed": True, "weight": 1,
         "required": True, "detail": "ok", "evidence": [], "hint": ""},
        {"id": "b", "title": "Not judged check", "group": "safety", "passed": None, "weight": 1,
         "required": True, "detail": "instrument failed", "evidence": [], "hint": ""},
        {"id": "c", "title": "Failed check", "group": "timing", "passed": False, "weight": 1,
         "required": True, "detail": "late", "evidence": [], "hint": "be faster"},
    ])

    page = render(doc)

    assert "not judged" in page
    assert "PASS" in page and "FAIL" in page
    assert "Not judged check" in page and "instrument failed" in page


def test_void_report_note_comes_before_checks() -> None:
    doc = minimal(
        void=True,
        verdict="void",
        summary="",
        infrastructure_error={"text": "replay differs at tick=10", "t": 0.1, "events": ["n1 line"]},
        run_id="rid-42",
        checks=[{"id": "a", "title": "Check A", "group": "functional", "passed": None,
                 "weight": 1, "required": True, "detail": "", "evidence": [], "hint": ""}],
    )

    page = render(doc)

    note = page.index("The platform could not judge this run; it does not count.")
    assert "replay differs at tick=10" in page and "rid-42" in page
    assert page.index("Checks") > note
    assert "VOID" in page


def test_report_reads_old_document_without_new_fields() -> None:
    doc = minimal(passed=False, checks=[{
        "id": "crc", "title": "CRC", "group": "functional", "passed": False, "weight": 1,
        "required": True, "detail": "bad frame", "evidence": [], "hint": "",
    }])

    page = render(doc)

    assert "FAIL" in page and "bad frame" in page
    assert "VOID" not in page
    assert "could not judge" not in page
