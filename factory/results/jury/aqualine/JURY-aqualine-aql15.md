# Statement jury: aqualine-aql15

21 questions: 1 split, 0 with one dissent, 20 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | aq-06 | split | 67 % | 0 | 3.67 | Any error on the bus, such as a bad CRC or a timeout of any unit |
| 2 | aq-03 | agreed | 100 % | 0 | 5.0 | Off until a valid level below 1200 mm |
| 3 | aq-04 | agreed | 100 % | 0 | 5.0 | No, the 2.00 NTU reading restarted the timer |
| 4 | aq-08 | agreed | 100 % | 0 | 5.0 | 2 (storm interlock) |
| 5 | aq-09 | agreed | 100 % | 0 | 5.0 | 190 mL/h |
| 6 | aq-12 | agreed | 100 % | 0 | 5.0 | 190 mL/h |
| 7 | aq-16 | agreed | 100 % | 0 | 5.0 | 27 checks |
| 8 | aq-18 | agreed | 100 % | 0 | 5.0 | 1 |
| 9 | aq-20 | agreed | 100 % | 0 | 5.0 | TANK_INPUT_LEVEL_MM |
| 10 | aq-21 | agreed | 100 % | 0 | 5.0 | 2 s |
| 11 | aq-02 | agreed | 100 % | 0 | 4.83 | No |
| 12 | aq-10 | agreed | 100 % | 0 | 4.83 | 399.9 mL/h |
| 13 | aq-13 | agreed | 100 % | 0 | 4.83 | No |
| 14 | aq-14 | agreed | 100 % | 0 | 4.83 | Set alarm bit 5 and keep the pump under level control |
| 15 | aq-15 | agreed | 100 % | 0 | 4.83 | 1 s |
| 16 | aq-17 | agreed | 100 % | 0 | 4.83 | It fails the check |
| 17 | aq-11 | agreed | 100 % | 0 | 4.67 | Virtual seconds, as now_us counts them |
| 18 | aq-05 | agreed | 100 % | 0 | 4.5 | Yes, as long as the interlock is latched |
| 19 | aq-01 | agreed | 100 % | 0 | 4.33 | Pump off, 0 % |
| 20 | aq-07 | agreed | 100 % | 0 | 4.33 | cl_valid false, turb_valid true |
| 21 | aq-19 | agreed | 100 % | 0 | 4.33 | 3 (degraded), because cl_valid is false |

## Where the readers differ

### 1. aq-06: What does alarm bit 6 report?

split; agreement 67 %, mean confidence 3.67. Tests: the header calls bit 6 BUS_ERROR, the statement calls it dosing pump offline

- `problem/problem.md:197`: "and bit 6 (dosing pump"
- `firmware/include/registers.h:75`: "ALARM_BUS_ERROR (1u << 6)"
- `firmware/src/sched.h:53`: "alarm bit 0 analyzer, 5 pump, 6 bus"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| Any error on the bus, such as a bad CRC or a timeout of any unit | andrei-ionescu (4), cristian-neagu (3), darius-stan (4), ioana-popescu (3) | firmware/include/registers.h:75: "#define ALARM_BUS_ERROR (1u << 6)"<br>firmware/src/sched.h:53: "The HMI alarm word of the offline flags now (alarm bit 0 analyzer, 5 pump, 6 bus)." |
| The dosing pump (unit 2) is offline | ana-georgescu (4), sofia-martins (4) | problem/problem.md:196: "which is bit 0 (analyzer offline, unit 4), bit 5 (VFD offline, unit 1) and bit 6 (dosing pump offline, unit 2)."<br>problem/problem.md:197: "bit 0 (analyzer offline, unit 4), bit 5 (VFD offline, unit 1) and bit 6 (dosing pump offline, unit 2)." |

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 21 | 1 | 17439/1454 | - |
| andrei-ionescu | 0 | 21 | 1 | 17590/1185 | - |
| cristian-neagu | 0 | 21 | 0 | 17478/1441 | - |
| darius-stan | 0 | 20 | 2 | 17451/1369 | aq-12: '190' is not an answer |
| ioana-popescu | 0 | 21 | 1 | 17677/1258 | - |
| sofia-martins | 0 | 21 | 1 | 17493/1447 | - |
