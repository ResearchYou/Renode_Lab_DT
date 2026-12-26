# Statement jury: coldgate-cg10-l1

18 questions: 1 split, 0 with one dissent, 17 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | cg-06 | split | 50 % | 0 | 3.0 | Send it on the bus and, as no device replies, answer `0x0B` after the timeout / Nothing in particular: the level 1 statement gives no rule for unit id 0 |
| 2 | cg-02 | agreed | 100 % | 0 | 5.0 | 2 ms |
| 3 | cg-04 | agreed | 100 % | 0 | 5.0 | No: `0x0B` must come 200 to 500 ms after the request left the bus |
| 4 | cg-05 | agreed | 100 % | 0 | 5.0 | It forwards `83 02` unchanged: a device's exception is a valid reply |
| 5 | cg-08 | agreed | 100 % | 0 | 5.0 | 0 (a number) |
| 6 | cg-09 | agreed | 100 % | 0 | 5.0 | 12 (a number) |
| 7 | cg-10 | agreed | 100 % | 0 | 5.0 | 4 bytes |
| 8 | cg-11 | agreed | 100 % | 0 | 5.0 | No: one frame per request, a silent unit is not retried |
| 9 | cg-12 | agreed | 100 % | 0 | 5.0 | From the end of the request frame on the RS-485 bus |
| 10 | cg-13 | agreed | 100 % | 0 | 5.0 | Nothing changes: the grader puts its own copy of `rs485.c` in place |
| 11 | cg-14 | agreed | 100 % | 0 | 5.0 | It stops after the host suite; the 32 s simulation does not run |
| 12 | cg-15 | agreed | 100 % | 0 | 5.0 | Within 1.2 s of its request |
| 13 | cg-16 | agreed | 100 % | 0 | 5.0 | Yes: all zero bytes are an empty receiver |
| 14 | cg-17 | agreed | 100 % | 0 | 5.0 | By the connection whose request it put on the bus for that transaction |
| 15 | cg-18 | agreed | 100 % | 0 | 5.0 | 2 minutes |
| 16 | cg-03 | agreed | 100 % | 0 | 4.83 | At any time up to 500 ms after the request, also at once |
| 17 | cg-01 | agreed | 100 % | 0 | 4.5 | It takes the two parts as one frame and forwards the reply: only 1.75 ms of silence ends a frame |
| 18 | cg-07 | agreed | 100 % | 0 | 4.5 | Close that client's connection |

## Where the readers differ

### 1. cg-06: You are at level 1. A client sends a request with unit id 0. What must the gateway do to pass level 1?

split; agreement 50 %, mean confidence 3.0. Tests: unit id 0 is named a broadcast at level 1 and no rule of level 1 says what to do with it

- `problem/problem.md:40`: "\| 6 \| unit id `unit` \| the RTU address: 0 is a `broadcast`, 1 to 247 are devices \|"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| Send it on the bus and, as no device replies, answer `0x0B` after the timeout | ana-georgescu (3), cristian-neagu (3), darius-stan (3) | problem/problem.md:147: "Each dead request gets exception `0x0B` 200 to 500 ms after the bus request, and the other client must still be answered within 1.2 s."<br>problem/problem.md:67: "a unit is silent or absent, or its reply is broken (wrong CRC, `truncated`, wrong address, wrong function); 200 to 500 ms after the request left the bus, or ..."<br>problem/problem.md:85: "A unit that does not reply gets the client exception `0x0B` (function + `0x80`)." |
| Nothing in particular: the level 1 statement gives no rule for unit id 0 | andrei-ionescu (3), ioana-popescu (3), sofia-martins (3) | problem/problem.md:40: "the RTU address: 0 is a `broadcast`, 1 to 247 are devices" |

The question's author could not tell either: Level 1 names the broadcast and has no rule for it.

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 18 | 0 | 10105/657 | - |
| andrei-ionescu | 0 | 18 | 0 | 10256/960 | - |
| cristian-neagu | 0 | 18 | 0 | 10144/624 | - |
| darius-stan | 0 | 17 | 0 | 10117/709 | cg-04: not answered |
| ioana-popescu | 0 | 18 | 0 | 10343/572 | - |
| sofia-martins | 0 | 18 | 0 | 10159/755 | - |
