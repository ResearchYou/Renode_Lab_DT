# Novelty: each claim against the nearest prior work

Of the fifteen claims below, none is new as a general idea without a qualification. Five are
known and must be cited as such. Seven are new combinations or known ideas moved to a new object. Three had no earlier
description in the searches made; for them the text may say "we found no earlier description",
not "we are the first".

**Verdicts.** *Known*: published before, with the same purpose. *New combination*: the parts are
known, joining them for this purpose was not found. *Not found*: the searches listed returned no
earlier description. One night of searching cannot show that none exists. `Qn` are the queries at
the end; keys are in [references.bib](references.bib).

| # | Claim of the thesis | Nearest prior work found | Verdict | Queries |
|---|---|---|---|---|
| 1 | A grader is tested with mutants of the reference solution (method 3) | [@clegg2019simulating] proposed it; [@challen2025accelerating] use it for nearly 800 questions; [@wrenn2019executable] have the same structure with hand-written wrong solutions | **Known.** Only the object is new: concurrent firmware judged on a simulated plant | Q1-Q4 |
| 2 | Mutants of the *starter* look for a pass shorter than the lesson (method 3, row 6) | A do-nothing submission is scored in [@zhu2025establishing]; no deletion or minimal edit of a starter was found | **Not found** | Q5, Q6 |
| 3 | A kill needs a failing check that concerns the broken rule, on every seed and phase (method 3) | The right reason: [@bartocci2023property]. Repeated runs: [@shi2019mitigating]. Unobserved pins: [@zhu2018mutation] | **New combination.** Each part is known; as an acceptance rule for a teaching grader it was not found | Q7-Q9 |
| 4 | A test suite that shares a process with the participant's code cannot be trusted (method 4) | [@mares2021security] states it and calls repairs futile; [@gast2025realworld] broke 11 of 11 systems; [@malone2023securely] separate the processes | **Known.** Our five forgeries are instances | Q10, Q11 |
| 5 | Evidence comes from outside the participant's process, from flash dumps, bus captures and plant state (method 4) | Principle: [@houlamy2026who]. An emulator that exports registers and memory for grading: [@nitta2022riscv]. Plant traces: [@juniwal2014cpsgrader] | **New combination.** The use as a defence against a hostile participant, on emulated hardware, was not found | Q10, Q12, Q13 |
| 6 | One source file can be honest on the host and hostile on the target, or the reverse (rows 16, 23) | None found. General flaw classes in [@wang2026androids] | **Not found** | Q10, Q12, Q14 |
| 7 | A red-team persona attacks the grader, which is repaired and attacked again (method 8) | [@zhong2026hardening] and [@wang2026androids] do this with measured success before and after | **Known** for agent benchmarks. New object: a teaching lab. Our numbers are weaker | Q11, Q14 |
| 8 | Simulated students who have only the statement test the statement (method 8) | [@nguyen2025synthesizing]: 20 simulated students, half must solve the task | **Known** for short Python tasks. New here: sessions of hours, on firmware, with tools and a journal | Q15-Q17 |
| 9 | A typing clock and a block allowance bound what a persona can do in a session (method 8) | A clock from human typing speed in dialogue research [@wang2026dont]; measured time of students [@hart2025time] | **New combination**, not calibrated on people, so not to be claimed as a model of time | Q18 |
| 10 | A limit comes from a requirement with a failure rate for a correct solution (method 5) | Producer's risk and guard bands [@jcgm2012evaluation]; thresholds learnt from labelled solutions [@juniwal2014cpsgrader] | **New combination.** Not found for graders. CPSGrader solves the same problem with data | Q19, Q20 |
| 11 | The reference is swept over seeds and start phases before the grader draws them (method 6) | Fixed or deterministic environments in [@juniwal2014cpsgrader] and [@garcia2026closed]; sampling argument in [@zhao2025need] | **New combination.** The start phase as a separate dimension was not found for graders | Q20, Q21 |
| 12 | A run has a third verdict, void, which is not charged (method 7) | Test inputs that say nothing about the system [@jodat2026automated]; no paper on teaching graders found. Platforms do report "failed to execute", so it is probably practice | **New combination** at most; weak evidence either way | Q22 |
| 13 | Firmware runs in an emulator and is graded on closed-loop behaviour (method 2) | [@garcia2026closed] for agents; [@juniwal2014cpsgrader] and [@nitta2022riscv] for students; the same emulator in a course graded by hand [@harms2025teaching] | **Known** in parts; the combination for students, with drawn faults, was not found | Q12, Q13, Q21 |
| 14 | A table of incidents shows which test found which defect of the grader, including what mutants and personas missed (method 1; results) | Studies of a single instrument: [@prasad2022making], [@zhong2025cognitive]. No comparison of the three kinds on one set of graders found | **Not found.** One group of authors, ten tasks, no independent audit | Q1, Q4, Q15 |
| 15 | Changed lines from starter to reference, stated per planned minute, limit the size of a task (results) | No published relation between changed lines and student time found; time from keystrokes [@hart2025time] | **New combination** at most: a local rule without data from people, not a contribution | Q18, Q23 |

## What weakened a claim most

1. **Claim 1.** The central idea was proposed in 2019 and is in use at a large scale. The thesis cannot
   present "a grader is a program, so it is tested like one" as its own.
2. **Claim 13.** Automatic grading of embedded work from simulator traces was published in 2014 for an
   online course, with accuracy against manual labels.
3. **Claims 4 and 7.** The futility of repairing an in-process grader was in print five years before
   our five repairs. The attack and repair loop exists with better measurement.
4. **Claim 8.** Simulated students as a filter for task descriptions exist, with a threshold and a
   comparison with people.
5. **The name.** By the usual strict definition the lab is a digital model, not a digital twin
   ([related-work.md](related-work.md), section 5).

## What can be claimed

The defensible contribution is the experience. It is a joint use of three instruments on ten graders of
emulated firmware, with a dated record of what each found and missed. Claims 2, 6 and 14 carry it. A
thesis built on claim 1 or 8 alone would be refuted by one citation.

## Search queries

All queries were generic. They named topics and public tools only. The web search returned pages in
English, so work in other languages is not covered.

| Id | Query (as sent, shortened where marked ...) |
|---|---|
| Q1 | systematic literature review automated grading and feedback tools for programming education |
| Q2 | mutation analysis evaluate autograder test suites student solutions faults instructor tests |
| Q3 | Simulating Student Mistakes to Evaluate the Fairness of Automated Grading ...; mutation testing autograder quality instructor test suite mutants LLM generated incorrect solutions 2025 2026 |
| Q4 | wheat chaff executable examples ... |
| Q5 | mutating the starter code OR do-nothing submission autograder validation minimal passing patch ... |
| Q6 | agentic coding benchmark reward hacking tests exploit validator empty agent red team benchmark graders arXiv 2026 |
| Q7 | mutation testing cyber-physical systems simulation controllers mutants flaky stochastic simulator ... |
| Q8 | mutation testing timing nondeterministic simulation mutant killed repeated runs probabilistic flaky kill statistical |
| Q9 | mutation testing embedded firmware emulator virtual platform hardware-in-the-loop mutants killed ... |
| Q10 | autograder security attacks students exploit autograder untrusted submissions same process sandbox paper; Comparing jailed sandboxes vs containers ... |
| Q11 | red team LLM agent attacks programming course autograder students cheating ... |
| Q12 | automatic grading embedded firmware in emulator students Renode OR QEMU autograder virtual hardware course deterministic grading paper; autograder graded embedded firmware emulator QEMU students microcontroller operating system course automatic tests in emulation paper |
| Q13 | educational lab platform emulated microcontroller firmware Renode Zephyr automatic grading students multi-node wireless ...; teaching embedded systems with emulator QEMU Renode simulation course ... |
| Q14 | test oracle independence trusted measurement observability autograder embedded student printf output spoof serial output grading trust |
| Q15 | LLM agents as simulated students to test programming assignments specification ambiguity find bugs in assignment autograder before release |
| Q16 | LLM simulated students validity criticism competence paradox novice learners simulation arXiv |
| Q17 | automatically validating CTF challenges ... LLM agent playtesting; LLM playtesting agents personas educational game ... predict human difficulty |
| Q18 | simulated typing speed OR time budget LLM agent persona human time model keystroke-level ... |
| Q19 | guard band decision rule measurement uncertainty false reject probability ... JCGM 106 |
| Q20 | probabilistic requirements tolerance pass/fail threshold simulation-based testing ... false failure rate |
| Q21 | simulation-based autograder robot OR control OR cyber-physical course randomized initial conditions repeated trials grading fairness ...; schedule-sensitive OR phase offset timing testing real-time embedded software sweep start offsets ... |
| Q22 | autograder reliability infrastructure failure OR grader error distinguish from student failure inconclusive verdict ... |
| Q23 | time on task programming assignment size lines of code student effort ... |

Further queries served the chapter and no single claim: digital twin definitions and twins in
education; firmware rehosting and emulation fidelity; co-simulation determinism; the usability scale
and synthetic respondents; hints and worked examples; the rule of three; remote and
hardware-in-the-loop labs; flaky tests in grading; insufficient tests in software benchmarks.
