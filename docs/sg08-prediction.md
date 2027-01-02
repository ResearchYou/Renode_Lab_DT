# sg08 prediction, written 2027-01-02 09:39, before the first pod and before the references

## Starters, graded at seed 1

| Starter | Exit | Failed checks | Why | Score |
|---|---:|---|---|---|
| level 1 (stubs) | 1 | host-tests, then nothing flown | every pure function answers 0 or false | 2/20 |
| level 2 (the level 1 reference) | 1 | complete, framing, reconnect, loss-report, catch-up, silent, full | no LOST frame (loss-report, catch-up, complete of the slow client); no silent timer, so its slot is never freed and the later clients are closed at accept (silent, full, framing, reconnect) | 12/32 |

Level 1 starter flown outside the grader: framing, selection, complete, bad-records, latency, reconnect fail
(nothing listens); run-completes passes.

## Typed lines

Level 1: sg_pure.c 75, sg_pure.h 0, server.c 130, sum about 205. Level 2 from its starter: about 20.

## Smallest margin

Level 1: 60 % (connections served 16 of at least 10, and virtual time 9.6 of 25 s).
Level 2: about 13 % (silent close about 3.51 s against the upper end 4.06 s); the SPEC already argues it.

## The rows of D9 (level 1, seed 1)

| Row | Exit | Sentence |
|---|---:|---|
| SG_NET_LATE_MS=1300 | 1 | run-completes: "your board first answered at 1.3xx s on the network; the other board starts at 0.500 s and waits for nobody (...)" |
| SG_PACED_FLOOD | 0 | none: 900 frames in 100 ms is under 1000 and board P keeps up; 20/20 |
| SG_RAW_BAD=1 | 0 | none, 20/20 |
| SG_RAW_BAD=2 | 0 | none, 20/20 |
| SG_RAW_BAD=3 | 0 | none, 20/20 |
| SG_RAW_BAD=4 | 0 | none, 20/20 |
