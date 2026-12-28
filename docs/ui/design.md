# Design of the lab's interface

Changes in order of priority. A-numbers are findings of [audit.md](audit.md), R-numbers sections of
[research.md](research.md). How it is built: [ide/README.md](../../ide/README.md).

## The page in one paragraph

The editor keeps the left, the panel the right, and neither covers the other. The top of the panel never scrolls away: Run
or Stop, and one line saying what state the work is in. Under it, four tabs: **Task**, **Results**, **Hints** (only if the
scenario has some), **Log**. Results opens with the verdict and one check to start with; from there a link goes to the
requirement in the task, one to the place in the log, one to the hints.

## Changes

| # | Change | Principle | Finding |
|---|---|---|---|
| D1 | **A result belongs to a run.** The page compares the result file before and after a run. Unchanged: "This run left no result", the last lines of output, and no old verdict. The blueprint's harness also deletes old results first | R6, R5 | A1 |
| D2 | **Six end states, each with its own word, sign and colour**: passed, failed, does not count (void), stopped, no result, build failed. Void says that it does not count, what to do, and copies the details for the instructor | R6, R2 | A4, A16 |
| D3 | **The editor gives way.** The panel takes its width out of what the workbench measures; under 860 px the two take turns, with a rail that keeps Run and the state in view | R7 | A2, A14 |
| D4 | **The task is in the panel**, and is the first tab until there is a result. A list of its sections; the place read is kept. No network | R3 | A3, A25 |
| D5 | **Results: verdict, start here, the rest.** The first failed check that is required is open; other failures follow with their reasons folded; passed and not-run checks are one line each until opened. Change since the last run and progress beyond the starter stand beside the verdict | R1, R4 | A6, A15, A16 |
| D6 | **Links from a check**: "See it in the task" goes to the place that names the check; "bus.log at 356281" shows the lines around it, in place, with a file list for the rest | R1, R3 | A7, A8 |
| D7 | **A run survives a reload.** The runner keeps the output; the page joins the run in progress. Stop shows "Stopping" until the server says it ended | R5 | A5, A11 |
| D8 | **Waiting**: time passed, how long the last run took, latest line. No percentage | R5 | A10 |
| D9 | **Hints, one at a time**, from `hints.md` beside the statement. A failed check offers the hints that name it. Not counted, not punished | R4 | A9 |
| D10 | **Keyboard and screen reader**: Ctrl+Alt+R runs or stops, Ctrl+Alt+J moves between editor and panel; the splitter and the tabs follow the usual patterns; state is a live region; the focus is never moved for the user | R8, R7 | A12, A13 |
| D11 | **Legible**: 13 px and up (12 px for logs and code), contrast tested, targets of 24 px, meaning in words and signs as well as colour; light or dark after the editor's theme | R8 | A18 |
| D12 | **The report**: a report for every run, a reason for every check, one column that fits any width and prints; harness, report and page read one list of checks (`results.json`, the format of the newer scenarios) | R1, R2 | A21 to A24 |
| D13 | Small: the script acts in the workbench only; Run waits for the pending save | | A19, A20 |

When a run ends the panel turns to Results, unless the reader changed the tab during the run: then the state line and a
mark on the tab say it, because an interrupted reader loses the place (inference from R3).

## Considered and rejected

- **The editor in a frame beside the panel** (the design of the dead page). Clean, but shortcuts and the clipboard
  must cross a frame, and the address of the lab changes for the platform. Injection stays; D3 removes its one drawback.
- **Task and results one above the other**, always visible. At 900 px of height each gets some 400 px, which is A6 again.
  Tabs cost one click; D6 saves the search. The evidence for "always both" is weak (R3).
- **Results in a bottom pane**, as judges do. It takes height from the code (R7), and reasons are long sentences.
- **A VS Code extension.** Native tabs and links to a source line, but to build, install and update in each image, and its
  views load inside frames. Worth it if links from compiler errors to the editor prove important.
- **Showing the report in the panel**, restyled. It is a document for the instructor and for the archive. One click opens it.
- **A percentage or a bar** while running: nothing it could be true to (R5).
- **A count, delay or price on hints or runs**: changes the teaching and the measurements of the thesis, not the page.
- **Rewriting reasons with a language model**: the grader is trusted because its words are fixed.
- **The CDN script**: a lab may have no network, and a script from outside would run beside the participant's code. The
  renderer (`marked` 9.1.6, MIT) is in the repository.

## Data

Old formats still work, in this order: `results.json` (all versions of `labkit.results/1`, also those without `void` and
`verdict`); else the `[PASS]` and `[FAIL]` lines of the log and the exit code, with a link to `report.html`. No path and no
endpoint changed. One exit code did: a blueprint run whose simulator never opened the UART ends with 3 (does not count), not 1. Added: `GET /api/events`, more fields in `GET /api/status`, and two optional
files, `problem/hints.md` and `output/results.json` of the blueprint.

## What I could not decide without a human

1. **Do participants get the hints in full?** A `hints.md` in the problem folder is also in their file tree. The page only
   paces them. If hints are measured, the server must hand them out.
2. **Side of the panel.** Judges put the task on the left; the file tree is there. Right was kept, untested.
3. **Whether opening Results by itself helps or disturbs**, and whether "start here" makes students skip the rest of the
   list. Five students with a think-aloud protocol would tell; language models would not.
4. **Shortcuts.** They are free in code-server 4.95.3 on Linux; other layouts and systems need a person at a keyboard.
