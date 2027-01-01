# Open questions: what a reviewer would attack first

The first attack will be that no person has used the lab. The second will be that the central idea
is already published. The first needs participants and the second needs only honest wording. The list
is in the expected order of attack. "Owner" marks a study with human participants: whether it is done
is the owner's decision, and it may need ethical approval at the institution. No effort or
duration below has been measured.

| # | Attack | Support in the literature | Cheapest study that answers it | People? |
|---|---|---|---|---|
| 1 | One small pilot with students (GhostTag) left praise and no measurements, so nothing is known about difficulty, time or learning | [@juniwal2014cpsgrader], [@li2017embedinsight] and [@kissich2023attest] report on courses; [@hullman2026human] asks for validation against people for claims about behaviour | A pilot on one small and one large scenario, with the editor and the run log recording time. It reports passes, minutes and the points where people stop. It cannot give a pass rate for a population | **Owner** |
| 2 | Personas are one capable model that cannot be ignorant on demand | [@yuan2026towards], [@scarlatos2026simulated], [@li2026can], [@xu2026too]; against: [@acquaye2026take], [@xiao2024llms] | (a) Repeat one round with a weaker model and one from another vendor, and compare the *defects found*. (b) Run the same sheets without the character text; if the outcome is the same, the sheet does nothing. Later compare the order of difficulty with the pilot of row 1 | No for (a) and (b); **Owner** for the comparison |
| 3 | Testing graders with mutants is known | [@clegg2019simulating], [@challen2025accelerating] | No study. Claim the experience with firmware, the mutants of the starter and the host/target split; cite the rest ([novelty.md](novelty.md)) | No |
| 4 | The mutants were written by the authors of the graders and share their blind spots | [@prasad2022making], [@macneil2024synthetic] | (a) Generate mutants of two references with a tool, run them at two seeds, count the survivors that are real defects. (b) Take the failed builds of persona sessions as wrong solutions nobody designed. Mistakes of real students would be better | No; **Owner** for student mistakes |
| 5 | The participant's code can still forge the native suite | [@mares2021security], [@gast2025realworld], [@houlamy2026who] | Move the judge into a separate process, repeat the known forgeries of the table in method 4, then give the red team a fixed number of attempts on the old and the new grader. Report attack success *and* passes of honest solutions, as [@zhong2026hardening] do | No |
| 6 | A grader may reject a correct solution that differs from the reference | Several correct solutions in [@wrenn2019executable]; hardened verifiers reject more honest work in [@zhong2026hardening] | Re-run every finished persona solution that a reviewer accepts as correct against the current grader, on the drawn range. Each failure is a false rejection to explain | No |
| 7 | One emulator, and no comparison with a board | [@wright2021challenges], [@koniarik2022experience], [@garcia2026closed] | Flash one reference and three of its mutants to a real STM32F4 board with stimuli from a second board; compare verdicts and timing. This tests one scenario, not the emulator | No |
| 8 | A failure rate of 14 % for a correct solution is compatible with 20 passing draws | [@hanley1983nothing], [@zhao2025need], [@jcgm2012evaluation] | For each limit, compute the margin from sensors and stimulus. For one scenario, draw 300 random runs of the reference: with no failure the bound is about 1 % | No |
| 9 | Usability scores from a model mean nothing | [@lukauskas2026plausible], [@li2025chatgpt]; no validation of the scale found | Have the model fill in the questionnaire from the result line alone, without the session. If the scores agree with the recorded ones, the scale only repeats the outcome. Then drop it or keep it as a note | No; **Owner** for a comparison with people |
| 10 | Minutes come from an uncalibrated typing clock | [@hart2025time] | Compare the assumed paces with keystroke logs of programming students, if a public data set permits it (not checked); otherwise log time in the pilot of row 1 | **Owner** if logged in the pilot |
| 11 | The hint ladders are untested | [@marwan2019evaluation], [@marwan2023isnap] | A round where personas must take the first hint can only show whether hints are *correct*. Whether they help needs a comparison with and without hints | **Owner** for the effect |
| 12 | "Digital twin" is the wrong word | [@pfeiffer2025towards] | No study. State once that the lab is a digital model in the strict sense, and keep the project's word as a name | No |
| 13 | The same kind of model wrote tasks, graders and mutants, played the students and reviewed | [@sjoberg2023improving] on indicators and concepts | A person who took no part re-judges a random sample of the incidents from the archived logs, blind to the recorded cause, and agreement is reported | **Owner**: one expert reviewer |
| 14 | Rules, harness and scenarios changed during the study | Section 8 of [method.md](method.md) | Freeze images, harness and rules, then run one last round per scenario and report only that round as the result | No |

## Order of work

If only three things are done, rows 5, 6 and 14 cost no participants and remove the attacks on the
grader itself. Row 1 is the only one that can support a sentence about students.
