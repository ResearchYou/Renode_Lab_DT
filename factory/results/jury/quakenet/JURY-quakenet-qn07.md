# Statement jury: quakenet-qn07

21 questions: 3 split, 0 with one dissent, 18 agreed, 0 not judged (fewer than 4 answers). The top of the list is the statement's ambiguity list.

## Ranking

| # | Question | Status | Agreement | Unclear | Confidence | Most common answer |
|---:|---|---|---:|---:|---:|---|
| 1 | qn-20 | split | 50 % | 0 | 3.83 | The next value of one counter shared by all frames of the station / Any value: only a retransmission must repeat it |
| 2 | qn-08 | split | 67 % | 0 | 3.83 | Wait: without a beacon there is no missing ACK bit |
| 3 | qn-02 | split | 67 % | 0 | 3.67 | Decided from the 200 samples collected so far |
| 4 | qn-04 | agreed | 100 % | 0 | 5.0 | 4975 samples |
| 5 | qn-11 | agreed | 100 % | 0 | 5.0 | Send both back to back in this slot, PICK first |
| 6 | qn-13 | agreed | 100 % | 0 | 5.0 | The network time at which the frame's first byte is expected to leave the radio |
| 7 | qn-16 | agreed | 100 % | 0 | 5.0 | 1000 mg |
| 8 | qn-17 | agreed | 100 % | 0 | 5.0 | 510000 us |
| 9 | qn-18 | agreed | 100 % | 0 | 5.0 | No |
| 10 | qn-19 | agreed | 100 % | 0 | 5.0 | Send nothing: one PICK per event |
| 11 | qn-21 | agreed | 100 % | 0 | 5.0 | 8 s |
| 12 | qn-01 | agreed | 100 % | 0 | 4.5 | Yes: bit 0 only has to be 0 within 10 s |
| 13 | qn-03 | agreed | 100 % | 0 | 4.5 | 5050 samples |
| 14 | qn-06 | agreed | 100 % | 0 | 4.5 | 4 transmissions |
| 15 | qn-05 | agreed | 100 % | 0 | 4.33 | Send no PICK: an unhealthy station must suppress it |
| 16 | qn-07 | agreed | 100 % | 0 | 4.33 | 101, the superframe that beacon opens |
| 17 | qn-09 | agreed | 100 % | 0 | 4.33 | PICK and HEARTBEAT |
| 18 | qn-10 | agreed | 100 % | 0 | 4.33 | At least one of the two did not arrive; the station cannot know which |
| 19 | qn-12 | agreed | 100 % | 0 | 4.17 | 123 |
| 20 | qn-14 | agreed | 100 % | 0 | 4.0 | After the first beacon |
| 21 | qn-15 | agreed | 100 % | 0 | 3.67 | 1200 ms |

## Where the readers differ

### 1. qn-20: Which value of seq must a station's PICK carry?

split; agreement 50 %, mean confidence 3.83. Tests: 'seq counts per sender' against 'at core level seq is sf / 10'

- `problem/problem.md:132`: "`seq` counts per sender"
- `problem/problem.md:160`: "at core level `seq` is `sf / 10`"
- `problem/problem.md:161`: "any per-sender increasing sequence is fine"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| The next value of one counter shared by all frames of the station | ana-georgescu (4), andrei-ionescu (3), sofia-martins (4) | problem/problem.md:132: "`seq` counts per sender. A retransmission repeats the same `seq`." |
| Any value: only a retransmission must repeat it | cristian-neagu (4), darius-stan (4), ioana-popescu (4) | problem/problem.md:132: "`seq` counts per sender. A retransmission repeats the same `seq`."<br>problem/problem.md:132: "A retransmission repeats the same `seq`." |

The question's author could not tell either: HEARTBEAT uses sf / 10, PICK has no rule, and the two together cannot be one increasing count per sender.

### 2. qn-08: A PICK was sent in superframe 100 and the beacons of superframes 101 to 105 are missing. What must the station do in superframe 101?

split; agreement 67 %, mean confidence 3.83. Tests: an ACK bit of 0 and no beacon at all are different events

- `problem/problem.md:187`: "a station keeps a sent frame pending until a beacon's ACK bitmap says"
- `problem/problem.md:270`: "schedule a retransmission with the same `seq` when"
- `problem/problem.md:285`: "Five consecutive beacons are not sent"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| Wait: without a beacon there is no missing ACK bit | ana-georgescu (4), darius-stan (4), ioana-popescu (4), sofia-martins (4) | problem/problem.md:187: "a station keeps a sent frame pending until a beacon's ACK bitmap says its bit arrived."<br>problem/problem.md:188: "If the next beacon's bit for your station is 0, retransmit the frame with the same `seq` in your slot in the next superframe, at most **3** times total." |
| Retransmit: no ACK has arrived | andrei-ionescu (3), cristian-neagu (4) | problem/problem.md:187: "a station keeps a sent frame pending until a beacon's ACK bitmap says its bit arrived." |

The question's author could not tell either: Line 188 needs a beacon with a 0; line 270 says 'when it is missing'.

### 3. qn-02: A working station has collected 200 of the 500 samples of the health window. What must health.ok be?

split; agreement 67 %, mean confidence 3.67. Tests: health before the window is full

- `problem/problem.md:258`: "maintain the"
- `problem/problem.md:305`: "every other station's bit 0 is 1 on every HEARTBEAT"
- `problem/problem.md:259`: "A station is unhealthy"

| Answer | Jurors (confidence) | Relied on |
|---|---|---|
| Decided from the 200 samples collected so far | ana-georgescu (4), andrei-ionescu (3), cristian-neagu (3), darius-stan (4) | problem/problem.md:259: "A station is unhealthy (`health.ok = false`) when that RMS is below **0.05 mg**;"<br>problem/problem.md:259: "A station is unhealthy (`health.ok = false`) when that RMS is below **0.05 mg**; a dead sensor reads a constant 1 g (so subtract the window mean, do not use ..."<br>problem/problem.md:259: "A station is unhealthy (`health.ok = false`) when that RMS is below **0.05 mg**" |
| True: the station counts as healthy until the window is full | ioana-popescu (4), sofia-martins (4) | problem/problem.md:305: "every other station's bit 0 is 1 on every HEARTBEAT."<br>problem/problem.md:262: "S5 must report status bit 0 = 0 within 10 s; every working station must report bit 0 = 1." |

The question's author could not tell either: The window is defined as 500 samples; nothing says what the RMS or the flag is before that. Only 'false' is excluded.

## Jurors

| Juror | Launcher exit | Answered | Quotes not in the text | Tokens in/out | Problems |
|---|---:|---:|---:|---:|---|
| ana-georgescu | 0 | 21 | 0 | 14562/907 | - |
| andrei-ionescu | 0 | 21 | 1 | 14713/1241 | - |
| cristian-neagu | 0 | 21 | 0 | 14601/1012 | - |
| darius-stan | 0 | 21 | 0 | 14574/947 | - |
| ioana-popescu | 0 | 21 | 1 | 14800/977 | - |
| sofia-martins | 0 | 21 | 0 | 14616/1108 | - |
