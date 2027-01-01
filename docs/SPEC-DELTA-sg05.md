# SPEC delta after the second flights (sg05)

Pods `sg05-p1`, `sg05-p2` (level 1) and `sg05-p3` (level 2), in `~/lab-runs/sg05/`, 67 flights of the repaired `gate.draw`, judged by
`trusted/tools/judge.py`. Predictions: [`sg05-prediction.md`](sg05-prediction.md). Times are from the plan's zero.

## Result

66 flights fail exactly the checks the model fails. Every accepted design passes every flight (seeds 1 and 2 of
both levels; the thread designs, the reference and `look40_udp_first` also with a 12 s stall).

## 1. `looks_every_100ms`, level 1 seed 1: the twin also fails `selection`

- The glued PING+HELLO of c0_1 (mask 15 to 3) crosses the switch at 1.862800 s. S's next look sends at 1.928600 s,
  65.8 ms later, records it queued under mask 15: past the 50 ms in which the old mask is allowed.
- Neither side is wrong: it depends on where the looks fall. The model fails `selection` on 139 of 200 other look
  phases of this plan. The check stays "sometimes" for this row.

## 2. A look design that sends late must keep its looks a period apart

- "Sleep 40 ms, look, send 5 ms after reading", with a full 40 ms sleep after the send, looks every 46 ms: a record
  that arrives just after a read waits 46 + 5 ms. The model refused it at `latency` (50.7 ms) and at `catch-up`.
  That is over the statement's 50 ms, so the judge is right.
- `look40_late_send` therefore sleeps 35 ms after a look that sent late. Flown: worst 46.4 to 46.9 ms.

## 3. The plan's forced spoiled records

With a HELLO 60 to 150 ms after the connect, slot 12 (260 ms) could come before anyone had subscribed, and
`bad_crc_ignored` passed seed 12. The forced spoiled slots are now 22, 25, 28 (460, 520, 580 ms).

## 4. No drawn plan makes a blocked send end with errno 105

The slow client's window takes about 2.5 s to fill after it stops reading, so a stall of at most 12 s blocks a send
for at most about 9.5 s, under the 10 s wait. Model: `thread_block` saw errno 105 in 0 of 100 plans with a 12 s
stall. A server that closes on errno 105 is therefore not caught. Not changed here: the stall range is the
statement's. The sg05 prediction that `thread_block` gets errno 105 once in the 12 s stall was wrong.

## 5. Smoke server

- `SG_SEND_TIMEO_MS` needs `CONFIG_NET_CONTEXT_SNDTIMEO=y`, which `firmware/prj.conf` does not set; the pod appends
  [`smoke.conf`](../trusted/smoke/smoke/smoke.conf). The reference design of step 3, and the starter, need a decision.
- A descriptor that has a sending thread is closed by that thread alone; the slot is free only then.

## Measured

- When the window opened again, S's next data followed P's window update by 35 to 81 us (reference,
  `thread_block`, `thread_timeo`) and by 72 us, 4.6 ms and 10.5 ms (`thread_dontwait`, 10 ms sleep). Part of the first data
  may be what Zephyr's TCP had already queued (inference from `net_tcp_queue`, which holds up to the peer's
  window), so these are not times of the application's send alone.

## 6. A transient connection could be owed no record

With the late HELLO a transient (open 0.53 s) with a split HELLO and one source had no record clear of both its HELLO
and its close: the reference passed 994 of 1000 level 2 seeds, and every accepted design failed some seed (first
study of this pass). A transient's mask now has two sources or more and its split HELLO is whole by 250 ms. Level 1
plans are unchanged. The 35 level 2 flights were flown again on the repaired plans (`sg05-p3`); the level 2 flights of
`sg05-p1` and `p2` are of the earlier plans and are not counted. The prediction file was not edited; its level 2 rows
hold for the repaired plans too.

## 7. After the review (1 January 2027): 60 ms instead of 50

The latency limit and the reaction time are 60 ms (`LATENCY_US`, `REACT_US`, `SG_LATENCY_US`). At 50 ms a server that looks every 40 ms and
sends 5 ms after reading kept 3.6 % of the limit. The times above are of the 50 ms limit. The 67 recorded flights were judged
again at 60 ms: the same checks fail on each, twin and model differ in the same one flight.
