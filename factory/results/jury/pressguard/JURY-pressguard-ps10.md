# Statement jury: pressguard-ps10

25 questions: 1 split, 2 with one dissent, 22 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | pg-18 | split | 60 % | 0 | 4.2 | LOCKOUT (7), like B |
| 2 | pg-16 | one dissent | 80 % | 0 | 4.0 | No, only once the pair has been open and closed and the reset edge can clear it |
| 3 | pg-07 | one dissent | 80 % | 0 | 3.8 | By 3: one timeout for each 30 ms without a valid telegram |
| 4 | pg-02 | agreed | 100 % | 0 | 5.0 | 200 ms |
| 5 | pg-03 | agreed | 100 % | 0 | 5.0 | Off for the whole dwell |
| 6 | pg-08 | agreed | 100 % | 0 | 5.0 | Two valid telegrams in a row, then a falling edge of RESET |
| 7 | pg-09 | agreed | 100 % | 0 | 5.0 | The connection stays passivated until a later RESET falling edge |
| 8 | pg-17 | agreed | 100 % | 0 | 5.0 | SAFE (8) |
| 9 | pg-21 | agreed | 100 % | 0 | 5.0 | 20 ms |
| 10 | pg-22 | agreed | 100 % | 0 | 5.0 | 45 ms |
| 11 | pg-24 | agreed | 100 % | 0 | 5.0 | Release both buttons and make a new two-hand start (ram returns to TDC), then another start at TDC |
| 12 | pg-25 | agreed | 100 % | 0 | 5.0 | From the INPUT showing the break arriving at the channel to the OUTPUT with VALVE_DOWN off leaving it |
| 13 | pg-05 | agreed | 100 % | 0 | 4.8 | No, no fault is latched |
| 14 | pg-12 | agreed | 100 % | 0 | 4.8 | STOPPED (6) |
| 15 | pg-20 | agreed | 100 % | 0 | 4.8 | 1 errors |
| 16 | pg-14 | agreed | 100 % | 0 | 4.75 | First released (NO open), then validly pressed (NO closed, NC open) |
| 17 | pg-15 | agreed | 100 % | 0 | 4.75 | No, both outputs must first go off together and come on again |
| 18 | pg-19 | agreed | 100 % | 0 | 4.6 | Ignore the bad one: nothing is latched while the silence stays within 20 ms |
| 19 | pg-23 | agreed | 100 % | 0 | 4.4 | The ram continues to TDC |
| 20 | pg-10 | agreed | 100 % | 0 | 4.2 | Yes: two valid telegrams and a closed E-stop pair are enough |
| 21 | pg-11 | agreed | 100 % | 0 | 4.2 | 3 s |
| 22 | pg-04 | agreed | 100 % | 0 | 4.0 | Yes, it starts |
| 23 | pg-06 | agreed | 100 % | 0 | 4.0 | Yes, 30 ms is a timeout |
| 24 | pg-13 | agreed | 100 % | 0 | 4.0 | Turn it off at once |
| 25 | pg-01 | agreed | 100 % | 0 | 3.2 | 425 ms |

## Where the readers differ

### 1. pg-18: Valve B's spool sticks open and channel B latches its valve fault. Which state must channel A report?

split; agreement 60 %, mean confidence 4.2. Tests: 'both channels lock out' against 'partner faults enter SAFE'

- `problem/problem.md:415`: "both channels lock out"
- `problem/problem.md:373`: "comm/partner faults enter SAFE"
- `problem/problem.md:449`: "no further down command on A or B after V1"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| LOCKOUT (7), like B | andrei-ionescu (4), darius-stan (5), ioana-popescu (5) | problem/problem.md:415: "Channel B detects the feedback fault within 30 ms of commanding off; both channels lock out; no further down-stroke for the rest of the segment." |
| SAFE (8), because its partner has a fault | ana-georgescu (3), sofia-martins (4) | problem/problem.md:309: "Communication passivated or partner fault; valve off"<br>problem/problem.md:373: "Latched input/valve faults enter LOCKOUT; comm/partner faults enter SAFE; faults clear on the reset falling edge when their clearing condition is met." |

The question's author could not tell either: The fault table asks A to lock out; no rule tells A how it learns of B's valve fault, and partner faults lead to SAFE.

### 2. pg-16: A discrepancy fault has just been latched and the pair has not yet been seen open. Is LAMP_RESET on?

one dissent; agreement 80 %, mean confidence 4.0. Tests: LAMP_RESET is described in three ways

- `problem/problem.md:252`: "a latched fault is waiting for the operator reset"
- `problem/problem.md:371`: "longer than 50 ms latches the pair's fault and sets `lamp_reset`"
- `firmware/src/inputs.h:57`: "True when a fault is latched and the pair has been both open, both closed and is waiting for"
- `firmware/src/stroke.h:44`: "e-stop fault latched until reset"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| No, only once the pair has been open and closed and the reset edge can clear it | ana-georgescu (4), andrei-ionescu (3), ioana-popescu (5), sofia-martins (4) | firmware/src/inputs.h:57: "True when a fault is latched and the pair has been both open, both closed and is waiting for the reset falling edge to clear it (LAMP_RESET)." |
| Yes, from the moment the fault is latched | darius-stan (4) | problem/problem.md:371: "A disagreement starts a 50 ms timer; longer than 50 ms latches the pair's fault and sets `lamp_reset`." |

The question's author could not tell either: The TODO table lights it at the latch, inputs.h only after open and closed, stroke.h ties it to the E-stop.

### 3. pg-07: The connection to the IO block stays silent for 100 ms after one valid telegram. By how much does comm_error_count grow in that time?

one dissent; agreement 80 %, mean confidence 3.8. Tests: 'once per 30 ms expiry' has two readings

- `firmware/src/supervision.h:50`: "true once per 30 ms expiry"
- `problem/problem.md:370`: "Any error increments the error count"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| By 3: one timeout for each 30 ms without a valid telegram | andrei-ionescu (4), darius-stan (4), ioana-popescu (4), sofia-martins (4) | firmware/src/supervision.h:50: "Watchdog: true once per 30 ms expiry; an expiry is a `timeout` error that passivates." |
| By 1: one timeout until the next valid telegram | ana-georgescu (3) | problem/problem.md:370: "A 30 ms gap without a valid telegram is a `timeout` error." |

The question's author could not tell either: The header can mean once per expiry of the watchdog or once every 30 ms; the statement never says what a long silence counts.

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 24 | 0 | 27331/1212 | pg-15: not answered |
| andrei-ionescu | 0 | 25 | 2 | 27482/1219 | - |
| cristian-neagu | 0 | 0 | 0 | 27370/1291 | no JSON object with answers in the reply |
| darius-stan | 0 | 25 | 1 | 27343/1108 | - |
| ioana-popescu | 0 | 23 | 0 | 27569/1148 | pg-04: not answered; pg-14: not answered |
| sofia-martins | 0 | 25 | 0 | 27385/1255 | - |
