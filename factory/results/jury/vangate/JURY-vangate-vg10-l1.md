# Statement jury: vangate-vg10-l1

21 questions: 0 split, 2 with one dissent, 19 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | vg-19 | one dissent | 83 % | 0 | 4.17 | Yes, because the 30 ms gap already constitutes a timeout |
| 2 | vg-12 | one dissent | 83 % | 0 | 3.67 | `7F 22 31`: at level 1 this identifier is unknown |
| 3 | vg-03 | agreed | 100 % | 0 | 5.0 | It is accepted: the frame with the wrong CRC did not move the reference, so the step is 2 |
| 4 | vg-04 | agreed | 100 % | 0 | 5.0 | From the second good frame on |
| 5 | vg-08 | agreed | 100 % | 0 | 5.0 | SoC 0 and BattLow 1 |
| 6 | vg-13 | agreed | 100 % | 0 | 5.0 | `7F 10 12` |
| 7 | vg-14 | agreed | 100 % | 0 | 5.0 | It ignores it: the speed in `0x300` and the counter reference of `0x101` stay as they were |
| 8 | vg-15 | agreed | 100 % | 0 | 5.0 | `gw_e2e_validate` in `gw_e2e.c` |
| 9 | vg-16 | agreed | 100 % | 0 | 5.0 | SoC 10 and BattLow 1 |
| 10 | vg-17 | agreed | 100 % | 0 | 5.0 | None: USART2 is never graded |
| 11 | vg-18 | agreed | 100 % | 0 | 5.0 | 1 frames |
| 12 | vg-21 | agreed | 100 % | 0 | 5.0 | 40 kW |
| 13 | vg-06 | agreed | 100 % | 0 | 4.83 | SpeedValid 0: the gap reset the count, and the second frame is the first of a new pair |
| 14 | vg-01 | agreed | 100 % | 0 | 4.67 | It is dropped as a jump: the `0x101` timeout restarts the counter check of `0x101` only |
| 15 | vg-09 | agreed | 100 % | 0 | 4.67 | -13 kW |
| 16 | vg-05 | agreed | 100 % | 0 | 4.5 | 1 |
| 17 | vg-07 | agreed | 100 % | 0 | 4.33 | It is reset: a frame dropped for its counter is an invalid `0x101` |
| 18 | vg-02 | agreed | 100 % | 0 | 4.17 | Only the CRC counter |
| 19 | vg-10 | agreed | 100 % | 0 | 3.67 | 60 ms later: the 100 ms period keeps running from the last periodic frame |
| 20 | vg-11 | agreed | 100 % | 0 | 3.67 | It sends `0x210` every 100 ms with all door bits 0 |
| 21 | vg-20 | agreed | 100 % | 0 | 3.67 | 13 0.1 km/h |

## Where the readers differ

### 1. vg-19: A good `0x101` arrives 35 ms after the previous accepted one, and no `0x300` was assembled in between. Must the firmware treat it as the first good frame after a timeout?

one dissent; agreement 83 %, mean confidence 4.17. Tests: (drafted by the model, kept after review) Whether a timeout is an event detected by `gw_cluster_tick` or only a condition observed during `0x300` assembly.

- `problem/problem.md:135`: "after a `0x101` timeout is accepted without comparing and sets the reference."
- `firmware/include/gw_cluster.h:35`: "Returns true when the 0x101 timeout condition"
- `firmware/include/gw_cluster.h:36`: "was active at now_us (the caller then calls gw_e2e_reset on the 0x101 validator)."

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| Yes, because the 30 ms gap already constitutes a timeout | ana-georgescu (4), andrei-ionescu (4), cristian-neagu (4), darius-stan (5), sofia-martins (4) | problem/problem.md:157: "an invalid `0x101` resets the pending count, and a timeout between two good frames also resets it."<br>firmware/include/gw_cluster.h:26: "A timeout between two valid frames resets the recovery count, so "two consecutive valid frames" never spans a timeout."<br>problem/problem.md:158: "a timeout between two good frames also resets it."<br>problem/problem.md:134: "The first good frame after start or after a `0x101` timeout is accepted without comparing and sets the reference." |
| No, because the timeout is only recognised when a `0x300` is assembled | ioana-popescu (4) | problem/problem.md:155: "If no accepted `0x101` has arrived yet or the latest is older than 30 ms when a `0x300` is assembled, `SpeedValid` is 0 and DispSpeed is 0." |

The question's author could not tell either: The rules define the timeout in terms of `0x300` assembly but also declare `gw_cluster_tick` as a separate timeout-advance function.

### 2. vg-12: You are at level 1. The tester sends `22 F1 90`. What must your gateway answer to pass level 1?

one dissent; agreement 83 %, mean confidence 3.67. Tests: the word table shows the VIN answer at every level; the level 1 section names one identifier

- `problem/problem.md:228`: "unknown identifier: `7F 22 31`. A request that is not 3 bytes long: `7F 22 13`."
- `problem/problem.md:56`: "\| `VIN` \| Vehicle Identification Number: the 17 ASCII characters read by DID `0xF190`."

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| `7F 22 31`: at level 1 this identifier is unknown | ana-georgescu (4), andrei-ionescu (4), cristian-neagu (4), darius-stan (4), sofia-martins (3) | problem/problem.md:16: "`gw_uds.c`: the `10 01`/`10 03` session answers, `22 F1 95`, and the unknown-identifier answer in `gw_uds_handle` — `TODO(diagnostics)`."<br>problem/problem.md:227: "An unknown identifier: `7F 22 31`."<br>problem/problem.md:227: "`22 F1 95` reads the software version, the four characters `VG03`: response `62 F1 95 56 47 30 33`. An unknown identifier: `7F 22 31`." |
| Either answer passes at level 1: the checks of level 1 do not send this request | ioana-popescu (3) | problem/problem.md:217: "Level 1's work is rules 1 to 5 (`gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `on_body` in `main.c`) and the first diagnostic services in `gw_uds.c`: about 200 l..." |

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 21 | 0 | 19967/1296 | - |
| andrei-ionescu | 0 | 21 | 0 | 20118/1215 | - |
| cristian-neagu | 0 | 21 | 0 | 20006/1221 | - |
| darius-stan | 0 | 21 | 0 | 19979/1115 | - |
| ioana-popescu | 0 | 21 | 0 | 20205/1138 | - |
| sofia-martins | 0 | 21 | 0 | 20021/1187 | - |
