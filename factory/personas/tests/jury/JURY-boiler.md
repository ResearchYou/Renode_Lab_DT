# Statement jury: boiler

3 questions: 1 split, 0 with one dissent, 2 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | bg-02 | split | 50 % | 1 | 3.67 | From the RESET press |
| 2 | bg-01 | agreed | 100 % | 0 | 5.0 | 200 ms |
| 3 | bg-03 | agreed | 100 % | 0 | 5.0 | No |

## Where the readers differ

### 1. bg-02: From when do the 5 s before a new start count?

split; agreement 50 %, mean confidence 3.67, 1 of 6 say the text does not decide it. Tests: two places give two starting points

- `problem/problem.md:9`: "the burner may start again after 5 s"
- `firmware/src/guard.h:3`: "The hold time runs from the trip"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| From the RESET press | andrei-ionescu (4), cristian-neagu (4), sofia-martins (4) | problem/problem.md:9: "the burner may start again after 5 s" |
| From the trip | ana-georgescu (5), ioana-popescu (3) | firmware/src/guard.h:3: "The hold time runs from the trip" |
| the text does not decide it | darius-stan (2) | not in the text: "a sentence nobody wrote" |

The question's author could not tell either: Statement and header differ.

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 3 | 0 | 1000/50 | - |
| andrei-ionescu | 0 | 3 | 0 | 1000/50 | - |
| cristian-neagu | 0 | 3 | 0 | 1000/50 | - |
| darius-stan | 0 | 3 | 1 | 1000/50 | - |
| ioana-popescu | 0 | 3 | 0 | 1000/50 | - |
| sofia-martins | 0 | 3 | 0 | 1000/50 | - |
