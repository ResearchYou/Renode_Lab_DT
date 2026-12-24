# What the lab is missing: ranked ideas for the student and the instructor

**Conclusion.** After real difficulty, students lose most time to two things the lab controls: a message that does not say what went wrong (1,238 minutes) and a statement that leaves a term or bound open (1,223 minutes). The report now has the fields to fix the first; the validators do not fill them yet, and that is the best next step. Second is stopping a run that the host tests have already failed.

Evidence is in [FEEDBACK-TABLES.md](../results/feedback/FEEDBACK-TABLES.md) (165 sessions, 334 stuck points, 8,738 minutes, 658 suggestions) and [RUN-TIME.md](../results/feedback/RUN-TIME.md). Personas are language models playing students, one reader coded the causes, and the minutes are the personas' own estimates. GhostTag holds 171 of the 334 points, most of them from early images. Read the numbers as a ranking, not as measurements of students.

Cost: S is under half a day, M is one to two days, L is more. These are guesses for one worker.

## Ranking

| # | Idea | Evidence that it is needed | Cost | Where it goes | State |
|---|---|---|---|---|---|
| 1 | Every failing check gives expected, got, when and where to read | "report" 34 points, 1,238 min; asked for 33 times in 6 scenarios; `error_messages` rated 2.3 to 3.0 | kit done; S per scenario | labkit, then each validator | kit built, no scenario uses it |
| 2 | Stop before the twin when the build or host suite is red | 56 of 170 failed runs, 11,890 command-seconds | S per scenario | entrypoints, `SCENARIO_CONTRACT.md` | proposed |
| 3 | Statement lint: each term, unit and bound of a check is defined once | "wording" 62 points, 1,223 min; asked for 91 times in all 8 scenarios | M | `factory/bin`, release gate | proposed |
| 4 | What changed since my last run | listed as a recurring ask in the lane brief, not a theme of its own in the mined suggestions; first pass took 6 and 7 runs in one VoltChain round | kit done; S to wire | labkit, `twin.py`, platform | kit built, not wired |
| 5 | Node logs and bus trace around the failure | "visibility" 12 points, 597 min (38 min median, the highest); asked for 41 times in 7 scenarios | M | labkit, collectors | proposed |
| 6 | Shorter runs | asked for 19 times in 7 scenarios; commands take 35 to 416 s | S to M | Dockerfiles, entrypoints, quad `gen_resc.py` | proposed, needs runs |
| 7 | Worked example and sample tests that cover each graded rule | asked for 49 times in 8 scenarios and 30 times in 4 | M per scenario | statements, `firmware/tests` | proposed |
| 8 | Class page for the instructor | no feedback evidence: personas are students | done as a sketch | `factory/instructor` | built |
| 9 | Hint tied to the failing check | "hints did not cover the blocked part" 2 points, 32 min; hints by topic asked for 11 times in 4 scenarios | S per scenario | validators, `hint` field | field exists |
| 10 | Progress while the twin runs | part of the 19 requests in row 6 | S | entrypoints, platform log | proposed |
| 11 | Quiet the log; name a platform failure | noise 11 requests in 3 scenarios; platform 10 points, 105 min, 9 requests | S | Renode scripts, entrypoints | proposed |
| 12 | Attach GDB to the twin | no request found for it; only the visibility points support it | M | IDE image, debug-only run | proposed, last |

## 1. A failing check that explains itself

Before, 34 stuck points came from a message that named the check and not the fault. In about 1,465 result files on disk (ad hoc count, no script kept), failing checks carried evidence in 1,030 of 1,076 cases for UnderDeck, but in none for HALO, AquaLine, GhostTag, QuakeNet and YubiKey. A hint was attached in VoltChain always, in QuakeNet and YubiKey sometimes, elsewhere never. PressGuard's failing details average 258 characters in one run-on sentence.

Built in labkit 1.3.0: `check(expected=, actual=, at=, see=)` and `window(label, start, end, checks=)`. The report opens with "Start here", the failing check to look at first, with expected and got side by side, the time, the fault window it fell in and the statement section to read. Windows are drawn on the timeline and on the plots. Old `results.json` files still render, and new keys are written only when used. Two defects in the old report were fixed on the way: HALO's bands and limits (1,455 and 573 in 195 files) were never drawn, and the score bar was always empty.

Next: fill the fields scenario by scenario. AquaLine already writes its fault windows as timeline text and can pass them to `window()`. Outside GhostTag, UnderDeck (115 min), PressGuard (90) and VoltChain (85) lose most to the message. **Do not print anything about a hidden stimulus that a participant could tune to**; `see` and the window label are enough there.

Research points the same way. In a study of 46 second-year students, [Hao et al.](https://arxiv.org/html/1906.08937v2) compared "what is wrong", "expected against actual" and added hints (abstract read, not the full paper). A [survey of feedback types](https://arxiv.org/html/2510.18923) reports that feedback with the correct response or an elaboration did significantly better than right-or-wrong alone.

## 2. Level 0: the first failing requirement in seconds

Of 170 failed persona runs, 56 already had a red build or host suite, and the twin ran anyway: 24 of 36 in PressGuard, 14 of 21 in UnderDeck, 18 of 22 in GhostTag.

| Scenario | Check the student can run | Command time, median | Does a red trusted host suite stop the twin? |
|---|---|---|---|
| AquaLine | `tests/run.sh` | 0.1 s | yes |
| VoltChain | `make && ./test_bms` | 0.7 s | a red build does; no host suite in the entrypoint |
| GhostTag | `scripts/check.sh` | 0.3 s | no |
| PressGuard | `make && ./test_sample` | 0.4 s | no |
| UnderDeck | `make && ./test_sample` | 0.2 s | no |
| QuakeNet | `make` | 0.1 s | a red build does; no host suite in the entrypoint |
| VanGate | none in `firmware/` | - | no |
| HALO, YubiKey | none in `firmware/` | - | none found |

So the ten-second target is already met in six scenarios: the compile and tests take under one second, and 6 to 14 seconds with a pod around them. What is missing is one shape:

- `/workspace/scripts/check.sh [FIRMWARE_DIR]` in every image, no network, no Renode;
- first a syntax-only compile with the flags of the real build, then the sample suite;
- output is `FAIL <requirement id>: expected X, got Y (statement section)`, first failure first, then a count;
- exit 0 for pass, 1 for a failed check, 2 for "did not compile".

The twin entrypoint runs the trusted suite first and, if it is red, writes a report with the twin checks as `passed: null` ("not judged"), not as failures. A `--full` switch keeps the present behaviour, because a student with one red host check may still want to see the machine move, and mutation batches need it. HALO, YubiKey and VanGate need a small native suite written first.

## 3. Statement lint

This is the most frequent request, and the only one present in all eight scenarios. A script can list every check title and detail, extract the numbers, units and identifiers, and ask that each appears in the statement, once, in the section named by the check's `see`. It cannot judge clarity, but it finds a limit that the grader applies and the text never states. Scenario or grader defects cost another 560 minutes, 475 of them on 23 and 24 December, and some of these are the same mismatch. Known gap: GhostTag's 3,072-byte stack is not documented.

## 4. What changed since the last run

Built: `labkit/compare.py`, reached by `results.write(out, previous=PATH)`, by `LAB_PREVIOUS_RESULTS=PATH`, or by `python3 -m labkit.compare OLD NEW`. The report lists checks fixed, broken and still failing, and metrics that moved. It says when the two runs drew different stimuli, and refuses to compare different scenarios. It never changes the verdict. To wire it, `factory/personas/twin.py` and the platform must mount the previous results file read-only. It is display data the participant may have edited, so it must stay out of grading.

## 5. Logs and trace around the failure

When a persona had to add a `printf` to see the state, it cost 38 minutes at the median, more than any other cause. First step: for the failing check's `at` time, show the last lines of each node's log and the bus frames within, say, 200 ms, folded under the check. Second step: a small trace page with one lane per node or bus on the same time axis as the windows. The trusted captures already exist for grading, so this is a rendering task. Hidden node logs need a filter, as they can reveal the stimulus.

## 6. Shorter runs

Median command time runs from 35 s (YubiKey) to 416 s (PressGuard on 2 CPUs). Pod start costs about 5 s, a cached image pull under 0.1 s and validation 1 to 3 s, so none of those matters. Renode takes 64 to 97 % and builds take the rest. The three changes with the best ratio:

1. **Prebuild the trusted firmware in the image.** AquaLine, VoltChain, HALO and GhostTag rebuild it on every run and spend 40 to 59 s before Renode. QuakeNet, with a prebuilt node and a warm build directory, spends 9 s. Expected saving 31 to 50 s a run. HALO and GhostTag compile the drawn stimulus in, so there it must first become data loaded at start, which is more work. Ccache is installed in the base image, but no scenario script found uses it.
2. **Do not pace UnderDeck to real time.** Each 50 s flight takes 50.15 to 50.17 s in every run, which is a clock and not a load. Renode [slows to real time unless `AdvanceImmediately` is set](https://renode.readthedocs.io/en/latest/advanced/time_framework.html), and no scenario sets it. One line in `gen_resc.py`; the gain is not measured. Running the two flights at once would save up to 50 s on its own if the CPUs allow.
3. **Run PressGuard's three segments in parallel.** In one reference run they took 143, 158 and 59 s one after another. In parallel the floor is 158 s instead of 360 s, given enough CPU and memory. It must be measured, because Renode already uses about two CPUs there.

For a run whose host suite is red, idea 2 saves more than any of these: the whole twin. CPU limits also matter: `aql14` took 349 s at 1 CPU, 170 s at 2 and 153 s at 4, though node load differed between those runs. **A snapshot after boot is not worth it**: loading the machines takes about 3 to 5 s, and [saved states are tied to the Renode version](https://renode.readthedocs.io/en/latest/basic/saving.html).

## 7. Examples and sample tests

Personas ask for one worked frame, one filled table, or one input and output pair. They also ask for sample tests on corner cases that only the graded suite covers. Rule for the contract: each graded requirement has either a sample test or a sentence saying that it is deliberately left to the student. The trusted suite stays hidden; the sample should cover the rule and not the values.

## 8. The class page

`factory/instructor/class_view.py SESSIONS --round R --starter DIR --output FILE` writes one static HTML page from recorded sessions. It has three parts: students (runs, first passing run, score, checks beyond the starter, hints), checks with the hardest first (pass rate and the run of each student's first pass), and pairs of similar solutions.

Two readings matter. A check that nobody passes is as likely a grader or statement defect as a hard task. Similarity removes the starter and ignores names and numbers. In nine rounds the median pair shared 20 to 56 % of its new code and the top pair 35 to 77 %, although every session worked independently. All of them are the same language model, so no threshold for real students can be taken from this: the page ranks pairs to read and accuses nobody.

For a real class, `results.json` lacks a student id, a submission time, hint use and a source hash. These belong to the platform's record around the file, not in the file the participant's container writes.

[EmbedInsight](https://arxiv.org/abs/1703.04514) reports that automated grading for embedded courses scales and that students were satisfied (abstract read only).

## 9. Hint tied to the failing check

The `hint` field exists; six of nine scenarios leave it empty. Fill it with a fixed text per check and per failure kind, shown after the second failure of the same check, which the comparison in idea 4 can count. No model is needed. It ranks low because hints were a stated cause in 2 points only, and the study in idea 1 was reported, in a search summary, to find no measurable effect of hints on performance.

## 10. Progress while it runs

Print one line per phase and one each few virtual seconds: `twin 12.0 of 30.0 s`. The student then knows whether to wait, and a hung run is visible.

## 11. Quiet log and named platform failures

YubiKey's flash `PSIZE` and `PG` "Unhandled write" warnings flood the participant's log; model those bits or filter that one line. Where a run dies outside the participant's code, the report should say "this was the platform, your work was not judged", in those words.

## 12. GDB attach

Renode serves GDB with [`machine StartGdbServer 3333`](https://renode.readthedocs.io/en/latest/debugging/gdb.html), and virtual time stops while the CPU is halted, so the plant and the other nodes wait at a breakpoint. That is something real hardware cannot offer. It must be a separate, ungraded run on the participant's node only: a debugger on a trusted node would expose the hidden stimulus. Nobody asked for it, so it comes last.
