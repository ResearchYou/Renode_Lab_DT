# Codebook for stuck points

One primary cause per stuck point. The codes and their labels come from `CATEGORIES` in
`mine_feedback.py`.

## Readers, and how far they agree

Three language models have read stuck points; no person has. The first reader gave the 334 codes of 24 December, the second
(1 January 2027) the 943 after them, and the third, larger model the points of the sessions after that (17 of `uv20` so far). A kappa here compares models that read what models wrote while playing students.

| Sample | Points | Equal | Kappa | 95 % interval | What it compares |
|---|---:|---:|---:|---|---|
| `blind_120` | 120 | 95 | 0.755 | 0.664 to 0.834 | the first reader's codes with the second's, who read 120 of the 334 points (seed 20270101) before seeing any code |
| `blind_60_new` | 60 | 54 | 0.867 | 0.754 to 0.956 | the second reader's codes with those of a third, larger model, who read 60 of the 943 points (seed 20270103) without the codes |
| `self_80` | 80 | 80 | 1.000 | none | the second reader with itself, in one session that still held its first answers: memory, not reliability; not to be quoted |

`python3 agreement.py` computes the numbers from [agreement.csv](agreement.csv). In `blind_60_new` five of the six differences
go one way: the second reader says `wording` where the third says `difficulty`. Where a persona "reread the rule until it was
clear", the two cannot be told apart from one sentence. So read the share of `wording` from 25 December on as an upper bound, and
take the two causes together when a few per cent matter.

## Definitions

The first version came from the category labels alone; the boundaries were sharpened after `blind_120`. No code was changed
after a comparison.

| Code | Side | Definition | Nearest neighbour and what decides |
|---|---|---|---|
| `difficulty` | lab | The information was there and the work itself was hard: the persona had to reason out the design or debug its own logic in the scenario. | `wording`: wording is a defect in the text or a rule missing from it; difficulty is hard work with the rule present. `report`: a check that names the failed property is enough even if terse; report means the message itself blocks diagnosis (generic cascading status, missing location, no expected value). `background`: background is a gap in C or toolchain knowledge; difficulty is the scenario reasoning. `clock`: clock is the line/time allowance refusing the work; difficulty is the size or logic of the work when time is not the blocker. |
| `wording` | lab | The statement is ambiguous, dense, undefined or omits a rule needed to answer the task; a rule is only discoverable in starter/test code or easy to read backwards. | `difficulty`: wording is a defect in the text, difficulty is honest hard work. `example`: choose `example` when a worked example, expected value or sample test is absent while the prose rule is clear; choose `wording` when the prose rule itself is unclear, undefined or absent. `scenario`: wording can be read several ways and no reading is plainly contradicted; scenario is when the statement, starter, test label or contract plainly contradict each other, or a trap check passes a wrong implementation. |
| `report` | lab | An existing report, message or check output does not say what went wrong, where, or with which expected value. | `visibility`: report is an unclear or misleading existing message; visibility is the absence of a view of internal state, where a printf, trace or state dump had to be added, or a dump stops before the relevant event. `difficulty`: a correct check naming the failed property can leave the persona to debug its own logic; report is when the message itself misleads or hides the cause. |
| `visibility` | lab | There is no view of the running state; the persona had to add a printf or trace, or wanted a slot/state layout dump that no output provides. | `report`: report is an unclear existing message; visibility is the absence of an output showing the state. `difficulty`: visibility names the missing observation, difficulty names hard reasoning with the observation present. |
| `loop` | lab | The feedback loop is slow or expensive: a compile slip or one hypothesis costs a twin run, or there is no cheap local way to exercise code. | `clock`: clock is the harness's line budget, typing rate, run cap or check cap; loop is the cost of the lab's own build/run/check cycle. `difficulty`: loop is the cost of trying, difficulty is the hardness of the problem. |
| `example` | lab | A worked example, expected value or sample test is missing. | `wording`: example is an absent illustration, expected value or sample test; wording is an unclear or absent rule. `difficulty`: if the header states the needed quantities but applying them is hard, difficulty; if it omits the method or gives no worked example, example. `scenario`: a weak trap check that passes a wrong implementation is scenario, not a missing example. |
| `background` | lab | The blocker is C or toolchain background: pointers, array parameters, declarations, `-Werror`, build flags, byte/endian representation. | `difficulty`: background is prior language or toolchain knowledge; difficulty is the scenario's own reasoning and protocol logic. `loop`: background is not knowing the concept; loop is knowing what to try but paying a full run per try. |
| `scenario` | lab | A scenario or grader defect: a limit, stimulus, contract or fixed API against the required behaviour, a statement/starter/test contradiction, a wrong or too-weak trap check, or a fixed struct with no field for state the task needs. | `wording`: scenario is a plain contradiction or defect; wording is ambiguous prose. `report`: scenario is a wrong, missing or contradictory check/contract; report is a correct check with an unhelpful message. `platform`: scenario is a defect in the lab's task; platform is a failure of the run or check to start. |
| `hint` | lab | Hints were used or present but did not cover the blocked part. | `difficulty`: hint is a missing or off-topic hint where hints were expected; difficulty is hard work without a hint complaint. `wording`: hint points to a hint ladder that misses the blocked part; wording points to the statement itself. |
| `none` | lab | The persona says it was not stuck, or names no blocker beyond a short note. | Use when the point itself says "not blocked" or "nothing blocked me"; a real defect that cost time gets that defect's code. |
| `platform` | platform | A platform failure: the run or check did not start or failed outside the lab, including "platform problem, not your code" and code 1 without a result. | `scenario`: platform is infrastructure or start failure; scenario is a lab or grader defect. `clock`: platform is a crash or start failure; clock is a time or cap limit. |
| `clock` | harness | Typing clock, run caps or check caps: the line budget or timing refused the run, or the block cap stopped work. | `loop`: clock is the allowance or cap itself; loop is the cost of a lab run or build. `artifact`: clock is the line/time/block allowance even when truncation corrupts an edit; artifact is a sandbox fault such as no shell, permission error or inaccessible logs. |
| `artifact` | harness | Persona sandbox problem: no shell, permission-denied shell command, lost edits, inaccessible logs, or wrapper usage. | `clock`: artifact is the sandbox environment; clock is the line/time/block allowance. `platform`: artifact is the persona wrapper or sandbox; platform is the run or check failing to start. |
| `uncoded` | lab | Not read yet. | Placeholder only; it has no real examples. |

## Two short real examples per code

Quotes are shortened from points in this data set.

- `difficulty`
  - "three separate bugs hiding behind the same symptom"
  - "Reserve, ratification and emission were out of step"
- `wording`
  - "The journal uncertainty rule ... took careful reading to see that only slot 0"
  - "the precedence paragraph lists the order ... easy to read backwards"
- `report`
  - "the flash error is just -1 with no offset"
  - "the failure only said 'payload for epoch N rejected'"
- `visibility`
  - "Nothing prints the slot layout, so I could not see the 16 leftover bytes"
  - "a printf probe ... never in tag-sample.log or gateway-*.log"
- `loop`
  - "had to burn a whole 2-4 minute twin run just to see a build error"
  - "no shell to compile locally; I had to wait a whole block for a single check"
- `example`
  - "without any worked example; I had to guess the covariance and gains"
  - "guessing what the hidden torn-write and page-rollover checks want; the sample suite has none"
- `background`
  - "gcc -Werror=maybe-uninitialized on best_key"
  - "memcpy(...) where mac_key is an array parameter: sizeof returned 8"
- `scenario`
  - "the journal contract contradicts itself: 4096-byte pages and 40-byte slots do not divide"
  - "No page or slot field in struct ghost_state"
- `hint`
  - "hints 1 and 3 answered other questions than the one I was blocked on"
  - "Last two hints ... were about parts I already had green"
- `none`
  - "Nothing really blocked me; I just had to find the ONE condition to delete"
  - "Not blocked, but had to reason carefully"
- `platform`
  - "three runs in a row returned 'platform problem, not your code'"
  - "platform error ... ended with code 1 without a result"
- `clock`
  - "311 changed lines had already used the 140 minutes, so there was no run left"
  - "the check command allows only 6 uses per block"
- `artifact`
  - "The Run button (run-twin) never worked, it only said Permission denied: shell"
  - "I could read only output/report.html, not the logs directory contents"
