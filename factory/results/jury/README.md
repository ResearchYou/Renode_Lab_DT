# Statement juries

`factory/personas/jury.py` (guide: `factory/personas/JURY.md`). Six persona readers answer
closed questions about a statement they have only read; a question on which they split is a
sentence two students would read differently.

## First live run, 25 December 2026, 00:04 to 00:15 (18 model calls, about 11 minutes)

| Scenario (surface) | Questions | Split | One dissent | Agreed | Questions the author of the questions could not answer from the statement |
|---|---|---|---|---|---|
| PressGuard (`ps10`) | 25 | 1 (pg-18) | 2 (pg-16, pg-07) | 22 | 13 |
| QuakeNet (`qn07`) | 21 | 3 (qn-20, qn-08, qn-02) | 0 | 18 | 11 |
| AquaLine (`aql15`) | 21 | 1 (aq-06) | 0 | 20 | 5 |

What it shows:

- The jury finds some ambiguity (five splits), for the price of eleven minutes and no
  cluster time, against hours for a persona round.
- **Agreement is not clarity.** The jurors are one model in six characters. On PressGuard's
  dwell time the statement gives 800 ms in one place and the check accepted 350 to 500 ms;
  all six jurors agreed on a third number, 425 ms, with mean confidence 3.2 of 5 (the lowest of the 25, the only trace of doubt), and in round 1 three personas lost
  45 to 120 minutes on exactly that rule. The questions' author marked 29 of the 67
  questions as "cannot tell from the statement" before any juror was asked (the list is in
  each `questions.json`, field notes, and in `~/lab-reports/20261225/X3.md`): writing the
  closed questions found more than the vote did.
- Use: the question file and its "cannot tell" list go to the scenario owner first; the
  vote is the second filter; an answer key (`jury-key.json`, from the reference's
  constants) turns the vote into a check that the statement leads to the RIGHT reading,
  which agreement alone does not show. Next step: jurors of a second model family.
