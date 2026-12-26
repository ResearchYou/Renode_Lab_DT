# Statement jury: carpatsat

20 questions: 1 split, 1 with one dissent, 18 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | cs-16 | split | 50 % | 2 | 3.17 | A command of its own that the statement names |
| 2 | cs-17 | one dissent | 83 % | 0 | 5.0 | 10 value |
| 3 | cs-03 | agreed | 100 % | 0 | 5.0 | 10 bytes |
| 4 | cs-04 | agreed | 100 % | 0 | 5.0 | 3 |
| 5 | cs-05 | agreed | 100 % | 0 | 5.0 | The command's counter (last accepted + 10) |
| 6 | cs-06 | agreed | 100 % | 0 | 5.0 | Yes |
| 7 | cs-07 | agreed | 100 % | 0 | 5.0 | 0 |
| 8 | cs-08 | agreed | 100 % | 0 | 5.0 | 6: SET_MODE is accepted only while the mode is SAFE |
| 9 | cs-11 | agreed | 100 % | 0 | 5.0 | 0 count |
| 10 | cs-12 | agreed | 100 % | 0 | 5.0 | 102: one counter over ACK and HK together |
| 11 | cs-14 | agreed | 100 % | 0 | 5.0 | SAFE |
| 12 | cs-20 | agreed | 100 % | 0 | 5.0 | NOMINAL: exactly 5.00 is not above, so there were never 3 consecutive |
| 13 | cs-13 | agreed | 100 % | 0 | 4.83 | 10 reports |
| 14 | cs-18 | agreed | 100 % | 0 | 4.83 | The given level 1 `planner.c`; `modes_switches` takes its decision as an input |
| 15 | cs-15 | agreed | 100 % | 0 | 4.67 | They pass: the repeated last value of a silent unit is not counted as too old |
| 16 | cs-19 | agreed | 100 % | 0 | 4.33 | Yes: the run ends 9.4 s after the second eclipse begins |
| 17 | cs-09 | agreed | 100 % | 0 | 4.17 | The counter in bytes 6-9 of the refused telecommand |
| 18 | cs-01 | agreed | 100 % | 0 | 4.0 | On: in SAFE the heater is on in eclipse |
| 19 | cs-02 | agreed | 100 % | 0 | 3.5 | SAFE |
| 20 | cs-10 | agreed | 100 % | 0 | 3.5 | Bytes 6-9 of what arrived |

## Where the readers differ

### 1. cs-16: The statement says you can try the host suite quickly on every edit. With which command?

split; agreement 50 %, mean confidence 3.17, 2 of 6 say the text does not decide it. Tests: whether the statement says how to run the host suite

- `problem/problem.md:152`: "You can try the host suite quickly on every edit; a red line names the call and what your function returned."

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| A command of its own that the statement names | cristian-neagu (3), ioana-popescu (3), sofia-martins (3) | problem/problem.md:152: "You can try the host suite quickly on every edit; a red line names the call and what your function returned." |
| the text does not decide it | ana-georgescu (4), andrei-ionescu (4) | problem/problem.md:152: "You can try the host suite quickly on every edit; a red line names the call and what your function returned." |
| `./run.sh up --build ide` and nothing else: the suite runs only inside a graded run | darius-stan (2) | problem/problem.md:152: "Start the IDE with `./run.sh up --build ide` and open `http://localhost:8443`; the task panel shows this statement, the results panel shows `output/report.ht..." |

The question's author could not tell either: The statement promises a quick host suite and names no command for it.

### 2. cs-17: Which value does the length field (header bytes 4-5) of a housekeeping packet carry?

one dissent; agreement 83 %, mean confidence 5.0. Tests: control

- `problem/problem.md:80`: "\| 0-5 \| primary header \| type 0, APID 0x02A, sequence flags 3, length field 10 \|"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| 10 value | ana-georgescu (5), andrei-ionescu (5), cristian-neagu (5), darius-stan (5), sofia-martins (5) | problem/problem.md:80: "type 0, APID 0x02A, sequence flags 3, length field 10"<br>problem/problem.md:80: "0-5 \| primary header \| type 0, APID 0x02A, sequence flags 3, length field 10"<br>problem/problem.md:80: "length field 10"<br>not in the text: "Telemetry housekeeping HK (17 bytes, computer to radio): ... length field 10" |
| 9 value | ioana-popescu (5) | problem/problem.md:55: "length \| number of data field bytes minus one" |

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 20 | 0 | 10848/1086 | - |
| andrei-ionescu | 0 | 20 | 1 | 10999/1085 | - |
| cristian-neagu | 0 | 20 | 1 | 10887/1076 | - |
| darius-stan | 0 | 20 | 3 | 10860/1208 | - |
| ioana-popescu | 0 | 20 | 0 | 11086/1028 | - |
| sofia-martins | 0 | 20 | 0 | 10902/1024 | - |
