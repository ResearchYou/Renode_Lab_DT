# The statement jury

Several persona readers answer the same closed questions about a scenario's statement before anybody
writes code. Where their answers split, the statement is ambiguous. A jury needs no cluster: one model call
per juror. It finds rules stated two ways, limits without an edge and undefined terms; it does not find a
wrong grader, a hard task or a defect that needs a run.

[jury.py](jury.py) is the tool, [jury_extract.py](jury_extract.py) the part that reads the surface.

## Steps

```bash
PY=~/lab-sessions/venv/bin/python; J=factory/personas/jury.py
Q=factory/results/jury/pressguard/questions.json; S=~/lab-sessions/surfaces/pressguard-ps10
$PY $J extract --surface $S --scenario pressguard-ps10 --out $Q   # numbers, rules, names; no model
$PY $J check   --surface $S --questions $Q                         # after writing questions into $Q
$PY $J prompt  --surface $S --questions $Q --persona darius-stan   # read what a juror will read
$PY $J ask     --surface $S --questions $Q --out ~/lab-sessions/jury/pressguard-ps10   # six model calls
$PY $J tally   --surface $S --questions $Q --out ~/lab-sessions/jury/pressguard-ps10 --key jury-key.json
```

`ask` goes through the persona harness's launcher (`sandbox-launcher.sh`, `run-block.sh`), which reads the
token itself; at most `--parallel` (3) calls run at a time. Run the same command again to ask only the jurors
without usable answers; the failed try is kept in `void/`. `--out` must lie outside every git repository.

## Questions

`questions.json` (`jury.questions/1`) holds the extraction and the questions. A question has an `id`, a
`template` (`jury.py` lists them), a `text`, either `options` or a `unit`, `refs` (the lines it tests, quoted;
`check` compares them with the surface), `tests` (what may be ambiguous) and, where the author cannot answer it
from the text, `cannot_tell`: that is already a finding. Write them by hand, or let `draft` propose some
(one model call, written to a separate file for review; questions with invented quotations are refused).
Include a few controls with an obvious answer: a jury that splits on a control was not reading.

A changed surface fails `check`: run `extract` again (it keeps the questions) and repair the quotations.

## What a juror gets

The persona's character (without pace, budget and hints), the statement and the headers with line numbers, and
the questions. Not the starter's `.c` files: a split may be settled there, which is still worth a sentence in
the statement. Not the `tests`, `refs`, `cannot_tell` or the key. Every tool is denied and the workspace is
empty; a juror who writes into it is void. Question and option order differ per juror.

## The verdict

- Agreement is the share of the most common definite answer. "unclear" is a vote against agreement, so six
  readers who cannot tell give 0 %.
- `split`: at least two jurors differ from the most common answer. `one dissent`: one does; read their
  quotation before acting. The ranking puts the least agreement first and, of equals, the higher confidence:
  readers who are sure do not ask.
- With a key (`jury.key/1`: `scenario`, `answers` by question id, taken from the reference's constants)
  the report opens with questions that most jurors answered against the key.
- A question needs `--quorum` (4) answers. Fewer usable jurors than that make the run void (exit 3).

## A mixed jury

By default all jurors are one model in different characters. `--providers FILE` adds others:

```json
{"schema": "jury.providers/1", "providers": [
  {"id": "second", "model": "MODEL-NAME", "endpoint": "https://HOST/v1", "key_env": "JURY_SECOND_KEY"}]}
```

`--jurors ana-georgescu,andrei-ionescu,cristian-neagu@second,ana-georgescu@second` then seats two on each; the same
persona may sit once per model. The endpoint must speak the OpenAI chat API. The file names the environment variable that
holds the key; a file with any other field is refused, and `ask` stops before the first call when the variable is
empty. Such a juror's config knows no other endpoint, and the owner token is not passed to it. The statement is sent to
that endpoint, so an outside service needs the owner's consent. The report lists who answered with which model.
No live call has been made through a second provider yet.

Jurors of one model share its habits, so agreement is weak evidence that a
sentence is clear. A split says where to look: the quotations show whether two sentences disagree or one juror
misread. The method is not yet calibrated: compare the
first live lists with the persona rounds' findings.

Example report, from the tests' fake launcher: [tests/jury/JURY-boiler.md](tests/jury/JURY-boiler.md).
