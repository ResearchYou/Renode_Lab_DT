# bn07 prediction (written before the model change, bus.py at 6e0d9d3b)

Q1 plan of the new level 1: six requests, three of them slow: one in the first request window
(0.3..0.6 s), with a poll scheduled 80..140 ms into its read; a pair from one requester at
4.5..4.8 s (chain True/False, as level 2's pair), with the fifth report queued at the pair's
instant so it waits through the read. Expect all three guarantees on 400 of 400 seeds
(200 at base 1, 200 at base 50001): >= 2 slow requests, a slow request with a queued report
still unsent at its READ, and a slow read spanning a token for the node and a poll for it.

Q2 reference: expect pass of all 16 level-1 checks on 400/400 seeds. Expected smallest margins:
`deferred` count, worst 1 token of limit 2 (50 %) or worst 2 of limit 2 (0 %, then limit 3,
33 %), derived as the least limit giving 25 % over the reference's worst; `outbox` worst 2..3
tokens of 6 (50..67 %); `reply`/`postponed`/`token`/`poll-answer` about 99.9 %; `frame-gap`
and other non-numeric checks pass. Expect `postponed` worst under 1 ms of 250 ms.

Q3 wrong firmwares of the new level 1. Existing checks in parentheses are `token`, `poll-answer`,
`turn`, `one-frame`, `outbox`.
- (a) `slow_in_bus_thread`: bus thread sleeps in the read; expect postponed, reply, token,
  poll-answer, turn, ignores fail on every seed (caught by existing token/poll-answer/turn), share 1.000.
- (b) `slow_without_postponed`: answer 300 ms late, no Reply Postponed; expect postponed always,
  turn always, ignores sometimes, one-frame sometimes (existing turn catches it), share 1.000.
- (c) `deferred_never`: expect deferred always, no existing check fails it, share 1.000.
- (d) `deferred_without_token`: expect deferred always, turn and ignores on about 40 % of seeds
  (existing turn catches it on those), share 1.000.
- (e) `stale_value`: expect reply and deferred always, frame-gap always (existing reply catches it),
  share 1.000.
- (f) `one_deferred_slot`: expect deferred always only (no existing check), share 1.000;
  `deferred_reuses_first`: expect deferred always only (no existing check), share 1.000.
- (g) `two_frames`: expect one-frame always (existing one-frame catches it), share 1.000.
- also `sleeps_20ms`, `outbox_never`, the codec rows: their old failures stay; expected newest
  failures from slow handling are postponed/deferred.

Q4 accepted alternatives of the new level 1: expect `single_reader` (one reader thread, queue of
4, reads one after another), `reader_per_request` (a reader per request, handles both at once) and
`postpones_all` (every request postponed, data with a token) pass every check on 400/400 seeds;
existing l1 alternatives (poller_1ms, waits_10ms, drop_25ms, drop_90ms) stay passing. The model has
no processor-cost model: cost is "not estimated".

Q5 typed lines: old level 1 155 and old level 2 184 by pace.typelined counting from their starters.
Move from reference/firmware-l2/src/turnkeeper.c: lines 31-34 (struct asked and the two queues),
58-75 (reader and the two threads), 77-85 (send_queued with a deferred answer first), 221-237
(request slow branch, 7 lines of it) -> about +30 typed lines at level 1 (~185..195, inside
60..250) and -30 at level 2 (~150..155, inside 60..250). Prediction: new level 1 193, new level 2 151.

Q6 level 2 after the move: keep level 2's plan unchanged (slow requests stay as regression: level 2
still checks every level 1 requirement, and the old plan must judge the same), keep its check list
of 22 checks with postponed/deferred shared from level 1. EXPECTED moves to level 1: `deferred_never`,
`deferred_without_token`, `one_deferred_slot`, `slow_without_postponed`; stays at level 2: the other
16 wrong rows, 11 alternatives and red-team rows; new level 2 rows: none expected. reference-l2's
margins on the 40 seeds of margins.json expect equal numbers (20 level-1 plans change margins because
the plan changed; level-2 model worst values equal the file's).