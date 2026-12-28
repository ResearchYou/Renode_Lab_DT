# What theory and users say about a tool like this

One section per topic. A source is listed only if I read it (the part noted). **Inference** marks what is my step from
the source to this lab. The searches found no study of a browser lab with a graded hardware simulator, so nearly
every step to this lab is one of transfer.

## R1. Feedback from automatic graders

- Students who looked at the feedback after a submission below full marks more often improved on the next one
  (p = 0.0063), an observation, not an experiment [1].
- In a comparison of compiler output, unit test results and generated text, students called the unit test results the
  most helpful; the generated text led to better performance [2].
- Students liked immediate feedback and a clear sign of progress. Some did not know what to do with terse feedback;
  they preferred plain words, and the authors keep the amount "within reasonable limits" [3].
- Many students try to "debug their solutions into existence" from the feedback alone. A nudge about where to look
  improved how they acted on it, without a loss in performance [4].

**Inference.** Put one thing first, the first failing check, with its reason; keep the rest one step away. Show progress
beside the verdict. Send the reader to the evidence and the requirement rather than to another run.

## R2. Error messages

- Recommendations collected from the literature: more readable, less cognitive load, context, a positive tone, hints, the
  right time [5] (I read a review of the report and its abstract, not the report).
- Developers prefer a message built as an argument (a claim with its grounds) unless a resolution is given; let them
  unfold more, and keep the fix apart from the explanation [6].
- Say precisely what happened, in plain language, near its source, and not by colour alone [7].

**Inference.** A failed check is claim (title), grounds (reason, expected and actual, the log line), and, apart from these
and on request, the hint. The words of a reason belong to the scenario; the page may order them but not rewrite them.

## R3. Split attention between statement, editor and results

- Learners who had to combine separated text and diagrams did worse than with an integrated format, in several
  studies [8] (an encyclopedia's summary of them).
- Two later experiments did not find the effect and doubt how robust it is [9].
- Interviewed students of a course inside an IDE valued having everything in one environment (8 people) [10].

**Inference.** Weak support for "all visible at once", better support for "do not make people search". So links carry the
reader from a check to its requirement and to its log line; the panel does not try to show three texts at a time.

## R4. Progressive disclosure and hints

- Show the few important things first, the rest on request; label the way there clearly; more than two levels usually
  fail [11].
- Most students in a programming environment used hints badly, by avoiding or by abusing them. A display that kept
  hints in sight without forcing them halved the unproductive use, in a small pilot [12].

**Inference.** Hints open one at a time, by choice, and the control is offered where the need arises, at the failed check,
not only in a tab. The page does not count or punish them: that is a teaching decision.

## R5. Waiting, and the state of the system

- Beyond 10 s, people need an estimate and a way to stop; a spinner is not enough. If time cannot be predicted, tell the
  steps. A bar that stalls near its end undoes the good [13].
- Always show the state of the system, soon after each action [14].

**Inference.** Show the time that has passed, how long the last run took, and the latest line of output. No percentage: the
page cannot know it. A state it does not know (a run with no result) must be named, not guessed.

## R6. Trust in the grader

- Students of a large course reported hours without a grader, results that had been wrong, and stress from both [15].
- Where hidden tests decided, some asked for more explicit expectations [16].

**Inference.** A void run and a run without a result must look unlike a failure, say that they do not count, and say what
to do. A result must carry its time, and an old one must never stand in for a new one.

## R7. What users of comparable tools report

These are single voices, chosen because they are about layout; they show that a problem exists, not how common it is.

- An online judge: the console cannot be moved, "on 13inch is impossible for me" [17]; after a redesign the log no longer
  scrolls in place and one must go to another screen for the raw text [18].
- A web IDE: the bottom pane opens by itself and takes height from the code, worst on laptops; others ask for one
  shortcut to toggle it [19].
- An online judge's own manual: printed output is hard to tell from the test messages, and its panel folds white space, so
  that expected and actual look equal when they are not [20].

**Inference.** Take width, not height; never cover the code; keep the raw log, white space kept, apart from the checks;
one key to run and one to move between panel and editor.

## R8. Accessibility

WCAG 2.2: meaning not by colour alone (1.4.1); contrast of text 4.5:1 (1.4.3) and of controls 3:1 (1.4.11); a visible focus
(2.4.7); a way without dragging (2.5.7); targets of 24 px (2.5.8); content usable at 320 px (1.4.10); messages announced
without taking the focus (4.1.3) [21]. The pattern for a splitter gives it the arrow keys, Home, End and Enter; the one
for tabs gives arrows, Home and End [22].

## Sources

Read on 29 Dec 2026.

1. Zhang et al. 2025, *Auto-grader Feedback Utilization and Its Impacts*. <https://arxiv.org/abs/2507.14235> (199 students; abstract, results)
2. Frankford et al. 2025, *A Survey on Feedback Types in Automated Programming Assessment Systems*. <https://arxiv.org/abs/2510.18923> (over 200 students; abstract, parts of the results)
3. Garcia-Dominguez and Beaumont 2025, *Experiences with Test-Driven Elaborated Feedback*. <https://www-users.york.ac.uk/~agd516/pdf/2025-autofeedback.pdf> (abstract, section 7)
4. Zamprogno, Holmes, Baniassad 2020, *Nudging Student Learning Strategies Using Formative Feedback*. <https://www.cs.ubc.ca/~rtholmes/papers/splash_2020_zamprogno.pdf> (abstract, introduction)
5. Becker et al. 2019, *Compiler Error Messages Considered Unhelpful*, through G. Wilson's review. <https://neverworkintheory.org/2021/09/02/compiler-error-messages-considered-unhelpful.html>
6. Barik et al. 2018, *How Should Compilers Explain Problems to Developers?* <https://static.barik.net/barik/publications/fse2018/barik_fse18.pdf> (68 developers; abstract, design principles)
7. Nielsen Norman Group, *Error-Message Guidelines*. <https://www.nngroup.com/articles/error-message-guidelines/>
8. *Split attention effect*, Wikipedia. <https://en.wikipedia.org/wiki/Split_attention_effect>
9. Cammeraat, Rop, de Koning 2020, *The influence of spatial distance and signaling on the split-attention effect*. <https://repub.eur.nl/pub/121858/Repub_121858.pdf> (abstract)
10. *In-IDE Programming Courses* 2025. <https://arxiv.org/abs/2501.17747> (8 interviews; findings)
11. J. Nielsen 2006, *Progressive Disclosure*. <https://www.nngroup.com/articles/progressive-disclosure/>
12. Marwan, Dombe, Price 2020, *Unproductive Help-seeking in Programming*. <https://isnap.csc.ncsu.edu/home/public/papers/MarwanITiCSE2020.pdf> (abstract, taxonomy)
13. Nielsen Norman Group, *Progress Indicators Make a Slow System Less Insufferable*. <https://www.nngroup.com/articles/progress-indicators/>
14. J. Nielsen, *10 Usability Heuristics*. <https://www.nngroup.com/articles/ten-usability-heuristics/>
15. *Autograder issues upset students at Berkeley*, 2018. <https://www.insidehighered.com/news/2018/11/30/autograder-issues-upset-students-berkeley> (one anonymous student)
16. Della Vedova 2025, *Improving Coding Assignments with Partial Auto-Grading*. <https://research.chalmers.se/publication/553430/file/553430_Fulltext.pdf> (students' comments)
17. <https://leetcode.com/discuss/feedback/1821348/suggestions-to-make-leetcode-better>
18. <https://leetcode.com/discuss/feedback/4303480/>
19. <https://anvil.works/forum/t/beta-make-better-use-of-vertical-space/10131>
20. <https://docs.codewars.com/training/troubleshooting/>
21. W3C, *Understanding WCAG 2.2*: use-of-color, contrast-minimum, non-text-contrast, focus-visible, dragging-movements, target-size-minimum, reflow, status-messages. <https://www.w3.org/WAI/WCAG22/Understanding/>
22. W3C, ARIA Authoring Practices: window splitter, tabs. <https://www.w3.org/WAI/ARIA/apg/patterns/>
