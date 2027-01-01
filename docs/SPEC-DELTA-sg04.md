# SPEC delta after the first flights (sg04)

Runs in `~/lab-runs/sg04/`. `gate.py` is unchanged; every item is a proposal for the next spec pass.
Times are from the plan's zero.

## 1. `look40_udp_first` is not accepted on the twin

- Old (SPEC §2): "Accepted designs include ... a loop that sleeps 10 or 40 ms and then looks at every socket without
  waiting, in both handling orders ...; the judge treats any action up to `REACT_US = 50 000 us` late as acceptable."
- Twin: `complete` fails at level 1, seeds 1, 2, 3 (`sg04-p6`, `sg04-p7`):
  `c1_4 has 28 of 29 required records, first missing (3, 58), by 5.751274 s`. The HELLO crosses the switch at
  4.800616 s, record 3/58 at 4.860258 s, 60 ms later, and c1_4 never gets it.
- Cause: a client accepted in one look is polled only in the next one, and that look handles datagrams first, so up to
  two looks (about 81 ms) lie between the HELLO and the subscription. Reading the new client in the look that accepts
  it (`SG_READ_AT_ACCEPT`) passes seeds 1, 2, 3 (`sg04-p7`).
- Wrong side: the model. Every time of its plan (connects, records) and every look is on one 20 ms grid: c1_4
  connects at 4.800000 s, the same instant as a look, and is read in the next one. The twin's looks drift off the grid.
- Decision (review, 1 Jan): the statement keeps one reaction time of 50 ms. A plan that says HELLO at the instant of
  the connect asks a look design for two looks in it, so the plan changes: the first HELLO comes 60 to 150 ms after the
  connect. The model's look designs start at a phase drawn for each run.

## 2. A server blocked in one loop goes deaf

- Old (host model): while `blocking_send_one_loop` waits for the slow client, datagrams wait in its socket; the blocked
  sender goes on as soon as the peer reads.
- Twin (`blocking_send_one_loop-l2s2`, `sg04-p4`): S blocks at 4.6 s. From 5 s on it acknowledges no PING and answers
  no SYN. P opens its window at 7.276965 s (`win=1666`, then 4096) and S sends nothing to the end at 12.5 s. Level 2
  seed 1 is the same; at seed 3 (`sg04-p6`) the 10 s wait ends at 14.421 s and S closes the slow client.
- Cause: nobody reads the datagrams, 50 a second fill S's receive pool (`NET_PKT_RX_COUNT`, 14 packets by default), and the stack
  drops everything that comes after, the window update too. It is not the blocked send: Zephyr 4.4.1 tries again at
  least every 100 ms (`send_check_and_wait`, `WAIT_BUFS_MAX_MS`, sockets_inet.c) and a window update gives the
  semaphore it waits on (tcp.c, `tcp_in`).
- So on the twin the row loses records for good and fails `complete` at every seed; `latency` fails at seed 3 alone.
- Wrong side: the model has no receive pool. Decision: it gets one. `thread_block` keeps its loop reading, so it stays
  an accepted design until a flight says otherwise; step 2 flies it.

## 3. The glued segment and the extra HELLO

- Old (SPEC D3): "some PINGs glued to the next frame (PING plus HELLO mask change in one segment)".
- `gate.client_task` sends that HELLO alone and then again in the PING+HELLO segment. P sends the glued segment only.
- Twin (`parser_one_frame_per_recv`): one more failed check than the model, `selection`:
  `c0_1 got source 4 at 1.920300 s with mask 3`. Wrong side: the model (the lone HELLO hides the fault).
- New (host model): no separate HELLO at a glued time.

## 4. Times come from the switch

- P's plan starts 500 ms after reset (`t0_us`), so both boards are up.
- `gate.evaluate` wants the sensor times of the capture and of P's log to equal the plan's. On the twin a sensor frame
  crosses the switch 170 to 683 us after its time, a SYN 231 to 400 us. `judge.py` checks every time of P against the
  plan (5 ms, else void) and hands `gate.evaluate` the plan with the switch's times.
- P's own clock lags Renode's: a `RECV` line's time can be before the switch time of the frame it read (-160 us,
  `sg04-p3`). No P time is subtracted from a switch time.

## 5. A race of 57 us (no side wrong)

`dup_filter_reset_reconnect`, level 1 seed 1: the twin also fails `latency`
(`c0_2 record 2/29 on the wire at 2.640300 s, 0.140016 s after its sensor frame`). Record 2/29 crosses the switch at
2.500284 s, c0_2's SYN at 2.500341 s: the twin's server reads the record before it accepts (and resets the filter),
the model the other way round. SPEC §6 lists `latency` for this row as "sometimes".
