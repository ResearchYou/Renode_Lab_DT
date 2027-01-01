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
        build={"ok": False, "errors": ["main.c:3:1: error: expected ';'"],
               "first_error": ["main.c:3:1: error: expected ';'", "   3 | int x", "     |     ^"],
               "log_tail": ["--- 0> main.c"]},
        checks=[{
            "id": "boot", "title": "Boots", "group": "functional", "passed": False,
            "weight": 1, "required": True, "detail": "", "evidence": ["plc: no boot"],
            "hint": "Compile first.",
        }],
    )

    page = render(doc)

    assert "Build failed" in page
    assert "The first error" in page
    assert "<h3>The first error</h3><pre>main.c:3:1: error: expected &#x27;;&#x27;\n" \
           "   3 | int x\n     |     ^</pre>" in page
    assert page.index("The first error") < page.index("Hint: Compile first.")
    assert page.count("main.c:3:1: error: expected") == 1  # the first error is not listed twice
    assert "--- 0&gt; main.c" in page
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
def chart(bands: list[dict], points: list | None = None) -> str:
    return render(minimal(series=[{"id": "s", "title": "S", "step": False, "bands": bands,
                                   "points": points or [[0.0, 0.0], [10.0, 2.0]]}]))


def test_a_value_range_is_a_horizontal_band_inside_the_plot() -> None:
    page = chart([{"from": 1, "to": 2, "label": "target"}])
    # 0..2 plus 5 % padding over 174 px: 2 is at y=19.9, 1 at y=99.0; full plot width.
    assert '<rect class="band" x="56" y="19.9" width="572" height="79.1"/>' in page


def test_halo_windows_and_limits_are_drawn_and_do_not_stretch_the_axis() -> None:
    page = chart([{"kind": "window", "name": "CAL", "x0": 5.0, "x1": 7.5}, {"kind": "limit", "name": "max", "y": 1.0}])
    assert '<rect class="window" x="342.0" y="12" width="143.0" height="174"><title>CAL: 5 to 7.5' in page
    assert '<line class="limit" x1="56" y1="99.0" x2="628" y2="99.0"/>' in page
    assert ">2.1</text>" in page and ">10.5</text>" not in page
    assert ">CAL</text>" in page and ">max</text>" in page


def test_a_window_outside_the_plot_is_left_out() -> None:
    assert '<rect class="window"' not in chart([{"name": "late", "x0": 50.0, "x1": 60.0}])


def test_failing_check_shows_expected_got_when_window_and_statement(capsys) -> None:
    results = Results("demo", "Demo")
    results.check("boot", "Boots", True, expected="unused", at=1.0)
    results.check("retry", "Retries a corrupt reply", False, detail="no retry", hint="Look at the CRC path.",
                  expected="50 to 200 ms", actual="812 ms", at=[5.128], see="Bus faults")
    results.window("F1 corrupt reply", 5.0, 5.5, checks=["other"])
    results.window("F2 silence", 9.0, 9.5, checks=["retry"])
    results.event(5.2, "bus", "bad CRC")
    results.event(7.0, "bus", "quiet")
    assert "expected 50 to 200 ms, got 812 ms" in capsys.readouterr().out

    page = render(results.to_dict())

    assert page.index("Start here") < page.index("<h2>Checks</h2>")
    for text in ("<dt>Expected</dt><dd>50 to 200 ms</dd>", "<dt>Got</dt><dd>812 ms</dd>",
                 "<dt>When</dt><dd>5.128 s</dd>", "<dt>Statement</dt><dd>Bus faults</dd>"):
        assert page.count(text) == 2  # in "Start here" and under the check
    # The failure time decides the window; the list of checks only when there is no time.
    assert "<dt>During</dt><dd>F1 corrupt reply (5 s to 5.5 s)</dd>" in page
    assert page.count('class="window hit"') == 1
    assert page.count('<tr class="in-window">') == 1
    assert "unused" not in page


def test_windows_named_by_a_check_without_a_time() -> None:
    results = Results("demo", "Demo")
    results.check("retry", "Retries", False)
    results.window("F2 silence", 9.0, 9.5, checks=["retry"])
    assert "<dt>Tested in</dt><dd>F2 silence (9 s to 9.5 s)</dd>" in render(results.to_dict())


def test_start_here_is_absent_on_a_pass_and_on_a_failed_build() -> None:
    results = Results("demo", "Demo")
    results.check("a", "A", True)
    results.check("b", "B", False, required=False)
    assert "Start here" not in render(results.to_dict())
    results.check("c", "C", False)
    assert "Start here" in render(results.to_dict())
    results.build(False)
    assert "Start here" not in render(results.to_dict())


def test_a_long_detail_becomes_a_list_and_a_short_one_does_not() -> None:
    long = "; ".join(f"n{i} at {i}.5 s no answer to the poll" for i in range(8))
    results = Results("demo", "Demo")
    results.check("a", "A", False, required=False, detail=long)
    results.check("b", "B", True, detail="x; y")
    results.check("c", "C", True, detail=long)
    page = render(results.to_dict())
    assert page.count("<li>n") == 16
    assert page.count("<summary>Details (8)</summary>") == 1  # the passing one is folded
    assert '<p class="detail">x; y</p>' in page


def test_score_bar_has_a_block_fill() -> None:
    # An inline span ignores width and height: the bar was empty at any score until 1.3.0.
    assert ".fill { display: block;" in render(minimal())


def test_a_failure_after_a_window_names_the_last_one_that_began() -> None:
    results = Results("demo", "Demo")
    results.check("hk", "HK in time", False, at=[3.11])
    results.window("science pass", 2.0, 6.0)
    results.window("CAL", 3.0, 3.06)
    results.window("CAL again", 3.5, 3.56)
    page = render(results.to_dict())
    assert "<dt>During</dt><dd>science pass (2 s to 6 s)</dd>" in page
    assert "<dt>Shortly after</dt><dd>CAL (3 s to 3.06 s)</dd>" in page


def test_report_escapes_first_error_lines() -> None:
    doc = minimal(build={"ok": False, "errors": [], "first_error": ["a.c:1: error: <tag> & x"], "log_tail": []})
    page = render(doc)
    assert "The first error" in page and "a.c:1: error: &lt;tag&gt; &amp; x" in page
