# sg05: prediction, written before the first pod

The host model with the plan repaired (first HELLO 60 to 150 ms after the connect, connects 0 to 19 ms late), a
receive pool of 14 packets, looks at a drawn phase. The 1000-seed studies were still running when this was written.

## What is expected on the twin

- Every flight fails the checks of the table below and no other. `thread_timeo` and `thread_dontwait` have no model
  row of their own: they are judged against `thread_block`.
- Worst time from a sensor frame to the last DATA byte (timed clients): reference, queue64, thread designs under
  1 ms; look10 up to 11 ms; look40 up to 41 ms; `look40_late_send` up to 48 ms. The model's looks sleep 0.5 to 1.0 ms
  over; the twin's sleeps are expected to end 0 to 0.5 ms over, so the twin may be a little under.
- Level 2, thread designs: S's blocked send goes on after P's window update within 100 ms (`thread_block`, Zephyr
  waits on the window's semaphore and tries again at least that often), 20 ms (`SO_SNDTIMEO`) and 11 ms
  (`MSG_DONTWAIT` and a 10 ms sleep). Inferred from `send_check_and_wait`, not flown.
- The 12 s stall: `thread_block` gets errno 105 once and goes on with the same bytes.

## Model verdicts (`gate.fly`, seeds 1 and 2; the stall is level 2 seed 1 with 12 s)

| flight | model failed checks | model worst latency, us |
|---|---|---:|
| reference-l1s1 | none | 300 |
| thread_block-l1s1 | none | 300 |
| thread_timeo-l1s1 | none | 300 |
| thread_dontwait-l1s1 | none | 300 |
| look10_udp_first-l1s1 | none | 11040 |
| look10_clients_first-l1s1 | none | 11040 |
| look40_udp_first-l1s1 | none | 40845 |
| look40_clients_first-l1s1 | none | 40845 |
| look40_late_send-l1s1 | none | 47438 |
| queue64-l1s1 | none | 300 |
| reference-l1s2 | none | 300 |
| thread_block-l1s2 | none | 300 |
| thread_timeo-l1s2 | none | 300 |
| thread_dontwait-l1s2 | none | 300 |
| look10_udp_first-l1s2 | none | 11114 |
| look10_clients_first-l1s2 | none | 11114 |
| look40_udp_first-l1s2 | none | 40950 |
| look40_clients_first-l1s2 | none | 40950 |
| look40_late_send-l1s2 | none | 47571 |
| queue64-l1s2 | none | 300 |
| reference-l2s1 | none | 300 |
| thread_block-l2s1 | none | 300 |
| thread_timeo-l2s1 | none | 300 |
| thread_dontwait-l2s1 | none | 300 |
| look10_udp_first-l2s1 | none | 11037 |
| look10_clients_first-l2s1 | none | 11037 |
| look40_udp_first-l2s1 | none | 41013 |
| look40_clients_first-l2s1 | none | 41013 |
| look40_late_send-l2s1 | none | 47967 |
| queue64-l2s1 | none | 300 |
| reference-l2s2 | none | 300 |
| thread_block-l2s2 | none | 300 |
| thread_timeo-l2s2 | none | 300 |
| thread_dontwait-l2s2 | none | 300 |
| look10_udp_first-l2s2 | none | 11215 |
| look10_clients_first-l2s2 | none | 11215 |
| look40_udp_first-l2s2 | none | 41097 |
| look40_clients_first-l2s2 | none | 41097 |
| look40_late_send-l2s2 | none | 47640 |
| queue64-l2s2 | none | 300 |
| reference-stall | none | 300 |
| thread_block-stall | none | 300 |
| thread_timeo-stall | none | 300 |
| thread_dontwait-stall | none | 300 |
| look40_udp_first-stall | none | 41013 |
| mask_ignored-l1s1 | selection | 300 |
| dup_filter_reset_reconnect-l1s1 | complete bad-records | 300 |
| parser_one_frame_per_recv-l1s1 | framing selection complete reconnect | 300 |
| looks_every_100ms-l1s1 | complete latency | 99213 |
| subscribed_before_hello-l1s1 | selection | 300 |
| silent-l1s1 | framing selection complete bad-records latency reconnect | - |
| mask_ignored-l1s2 | selection | 300 |
| dup_filter_reset_reconnect-l1s2 | bad-records | 300 |
| parser_one_frame_per_recv-l1s2 | framing selection complete reconnect | 300 |
| looks_every_100ms-l1s2 | selection complete latency | 100836 |
| subscribed_before_hello-l1s2 | selection | 300 |
| silent-l1s2 | framing selection complete bad-records latency reconnect | - |
| blocking_send_one_loop-l2s1 | framing complete reconnect loss-report catch-up silent full | 300 |
| send_short_as_all-l2s1 | framing complete bad-records loss-report catch-up | 300 |
| lost_count_wrong-l2s1 | loss-report | 300 |
| silent_by_keepalive-l2s1 | framing complete reconnect silent full | 300 |
| serve_fifth-l2s1 | full | 300 |
| blocking_send_one_loop-l2s2 | framing complete reconnect loss-report catch-up silent full | 300 |
| send_short_as_all-l2s2 | framing complete bad-records loss-report catch-up | 300 |
| lost_count_wrong-l2s2 | loss-report | 300 |
| silent_by_keepalive-l2s2 | framing complete reconnect silent full | 300 |
| serve_fifth-l2s2 | full | 300 |
