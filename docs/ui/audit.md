# Audit of the lab's user interface, as of `691390a2`

What the interface did before the redesign. Line numbers are those of commit `691390a2`
(`git show 691390a2:<file>`). How each finding was seen:

- **real**: in code-server 4.95.3 (the version of `docker/Dockerfile.ide`), started without the container, behind a
  stand-in for nginx that does the same script injection;
- **stand-in**: with a picture of the editor and recorded results (`ide/tests/fixtures/`), driven in Firefox;
- **read**: from the code only.

"Contract", `results.py` and `report.py` are the factory's `SCENARIO_CONTRACT.md` and `kit/labkit/`, which newer
scenarios are built with.

## Where the page comes from

The page a participant sees is code-server with `panel.js` injected by `ide/nginx.conf:85`. `ide/panel/index.html` is
**not** that page: its editor frame asks for `/cs/` (`index.html:180`), a path `nginx.conf` no longer has. The
statement view and the script from a CDN (`index.html:215`) live only in this dead page.

## Findings, by weight

| # | State | Finding | Where | Seen |
|---|---|---|---|---|
| A1 | failed build | **An old report is shown as this run's result.** A run that ends without writing a report leaves the earlier one in place, and the page loads it 0.5 s after the end: "FAILED (exit 2)" above a green "PASS, 32 of 32". The blueprint's own harness does this on each build error, because it removes only the UART log | `panel.js:236-247`, `docker/scripts/run_test.sh:9` | stand-in |
| A2 | all | **The panel covers the editor.** It is laid over the page at a fixed position and the editor is not told: the right 420 px of code, tabs, the preview of the statement and the scroll bar lie under it | `panel.js:31-46` | real |
| A3 | first load | **The task statement is not on the page.** The panel has a log and a report. A participant must find `problem.md` in the file tree and know the shortcut for the preview, which then opens under the panel (A2) | `panel.js:414-438` | real |
| A4 | void run | **A void run reads "FAILED (exit 3)"**, in red. The contract gives 3 to runs that do not count (section 3) | `panel.js:236-245` | stand-in |
| A5 | running | **A reload loses the run.** The log is gone and Run is enabled; pressing it prints "already running" and "FAILED (exit 1)" while the first run goes on | `panel.js:266-337`, `runner.py:31-36` | stand-in |
| A6 | failed check | The result is shown twice, as a wall of log lines and as a report made for a page of 960 px in a frame of 420 by 400 px. The first failing check is below the fold in both | `panel.js:110-115`, `report.py:51` | stand-in |
| A7 | failed check | Reasons point into a log ("Look at bus.log 356281") that the page gives no way to open: the output folder is not in the workspace | `start_ide.sh:40-41` | real |
| A8 | failed check | Nothing links a check to the requirement that defines it, though statements name the check ids in a table | `panel.js` | read |
| A9 | hint | **There is no place for hints.** The contract asks for a ladder in `docs/hints.md` (section 2); it never reaches the IDE image, and the page has no control for it | `docker/Dockerfile.ide:40-47` | read |
| A10 | running | No elapsed time, no estimate, no sign of life when the harness is quiet. Half of 1,220 recorded runs took over 114 s, one in ten over 415 s | `panel.js:210-217` | stand-in |
| A11 | stop | "Stopped" is printed at once, whatever the server did. A stop in the first moment is ignored by the server ("starting") and the run goes on | `panel.js:339-351`, `runner.py:150-151` | read |
| A12 | keyboard | The panel cannot be resized or, from the editor, reached or run by keyboard: the handle takes a mouse only and there is no shortcut. No focus style is defined | `panel.js:415`, `panel.js:452-456` | stand-in |
| A13 | screen reader | The end of a run is announced by nothing: no live region, no heading, an untitled frame | `panel.js:414-438` | read |
| A14 | narrow | At 700 px the panel takes 60 % and leaves 42 px of code | `panel.js:5-6` | stand-in |
| A15 | second level | The level appears only inside the report, as "variant: level-2". Nothing says what changed since the last run | `report.py:170` | stand-in |
| A16 | all passed | Same layout as a failure, the word PASS at the end of two scroll areas | `panel.js:246` | stand-in |
| A17 | first load | "No report yet." without what to do. A report whose title contains "error" is taken for a missing one | `panel.js:435`, `panel.js:474` | stand-in, read |
| A18 | all | Text of 11 px, contrast down to 3.3:1 (`#666` on `#0d1117`), buttons 19 px high | `panel.js:133-186` | stand-in |
| A19 | all | The script is injected in every HTML answer of code-server, four times in one session with a preview (web views, the extension host), not only in the workbench | `nginx.conf:81-85` | real |
| A20 | all | Run reads the saved file, and saving waits 500 ms: Run right after a keystroke can build the older text | `settings.json:9-10` | read |

## The report (blueprint only)

| # | Finding | Where |
|---|---|---|
| A21 | Firmware that prints no LED line gets **no report at all**, the case in which a beginner most needs one | `generate_report.py:328-336` |
| A22 | A check has a name and PASS or FAIL, no reason | `generate_report.py:263-272` |
| A23 | Two fixed columns at any width, no viewport, dark only; platform and firmware are fixed text | `App.vue:31-35`, `ReportHeader.vue:9-10` |
| A24 | The report counts six checks, the harness four others: the two can disagree | `run_test.sh:28-31`, `generate_report.py:263-272` |
| A25 | The statement tells the participant to run `docker-compose` and to press refresh, neither of which is needed | `ide/problem/problem.md:14-18` |

## Can the present page show what newer scenarios return?

Newer scenarios write `results.json`, schema `labkit.results/1` (`results.py:443-482`), and a `report.html` rendered
from it. The page **never reads `results.json`**. It shows `report.html` in a frame, so all content is reachable, but:

| In the result | On the present page |
|---|---|
| `verdict` pass, fail, void (`results.py:450`) | void is contradicted by the log's FAILED (A4) |
| `checks[].passed` null with `not_run`, or not judged (`results.py:188-197`) | in the report only |
| `detail`, `expected`, `actual`, `at`, `see`, `hint` (`results.py:141-160`) | in the report only; no link follows from them (A7, A8) |
| `build.errors` (`results.py:286-296`) | in the report only |
| `task`, progress beyond the starter; `previous`, change since the last run | `task` in the report; `previous` is absent from all 19,430 recorded results, since nothing passes the earlier file to the harness |
| `run.renode_cpu_seconds` and `renode_cpu_budget` (`turnkeeper-scn/trusted/tools/grade.py:244`) | nowhere |

In 16,410 of the 29,234 recorded checks that give an expected value, `actual` repeats `detail` word for word
(`grade.py:107-108`): a page that prints both says everything twice.

## What the persona sessions add

528 sessions of language models playing students (`factory/results/personas/`), on a command line, not on this page.
They are evidence about texts, not about layout, and not about people.

- "Error messages" is their lowest rating of eight, 2.9 of 5 (task clarity 3.8, learning 4.2).
- Several ask for the log line beside the failed check: "Show the first failing check plus one or two lines of the
  relevant trusted log right in the run summary" (`pressguard/ps19-l4--cristian-neagu`), likewise `quiettick/qt04-l1--ana-georgescu`
  and `tidemark/tm10-l2--darius-stan`. "10 red checks with long messages pointing at bus.log line numbers I had to
  decode" (`turnkeeper/bn06-l2--darius-stan`).
- 28 of the 44 sessions that did not pass took no hint.
