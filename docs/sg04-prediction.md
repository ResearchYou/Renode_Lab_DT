# sg04: predictions, written before the first pod (2027-01-01 12:47)

Twin (two F746, quantum 100 us). All numbers below are guesses.

- Worst latency, sensor frame to last DATA byte on the switch, fast client, right server: 1.5 ms (limit 50 ms).
- P's receive pool peak in level 2 with a 12 s stall: 100 of 256 RX packets (one per unread 47-byte segment, about 87, plus traffic).
- Processor seconds of one run: level 1 (9.6 s virtual) 18 s; level 2 (12.5 to 16 s virtual) 30 s.
- Failed checks in the host model (`gate.fly`, seeds 1 and 2; the prediction for the twin is the same):

| Row | L | seed 1 | seed 2 |
|---|---:|---|---|
| reference | 1 | none | none |
| mask_ignored | 1 | selection | selection |
| dup_filter_reset_reconnect | 1 | complete, bad-records | complete, bad-records, latency |
| parser_one_frame_per_recv | 1 | framing, complete, reconnect | framing, complete, reconnect |
| looks_every_100ms | 1 | selection, complete, latency | selection, complete, latency |
| look40_udp_first | 1 | none | none |
| silent | 1 | every run check but run-completes | every run check but run-completes |
| reference | 2 | none | none |
| blocking_send_one_loop | 2 | framing, complete, latency, reconnect, loss-report, catch-up, silent, full | same |
| send_short_as_all | 2 | framing, complete, bad-records, loss-report, catch-up | same |
| lost_count_wrong | 2 | loss-report | loss-report |
| silent_by_keepalive | 2 | framing, complete, reconnect, silent, full | same |
| serve_fifth | 2 | full | full |
| look40_clients_first | 2 | none | none |
