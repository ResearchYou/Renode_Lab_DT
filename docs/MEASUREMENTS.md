# TurnKeeper: the references on the twin (bn04)

Runs under `~/lab-runs/bn04/`. Tables are from [`trusted/tools/proof.py`](../trusted/tools/proof.py)
and [`rows.py`](../trusted/tools/rows.py). Image `renode-lab/base:zephyr4.4.1-renode1.16.1`, a
fresh Renode process per run.

## Proof: 40 seeds a level (1..20, 50001..50020)

`bn04-proof2-l1`: **level 1, 40 of 40 runs pass every check** (10 checks). `bn04-proof2-l2`:
**level 2, 40 of 40** (18 checks). Seed 1 flown twice in each batch: `bus.log` equal.

Worst value over the 40 seeds; "model" is `bus.py`'s worst on the same plans.

| L | Quantity | Limit | Twin | Seed | Margin | Model |
|---|---|---:|---:|---:|---:|---:|
| 1 | first byte after a token or poll, us | 15000 | 54 | 15 | 99.6 % | 16 |
| 1 | reply, us | 250000 | 20 | 50001 | 100.0 % | 16 |
| 1 | tokens a report waited | 6 | 2 | 3 | 66.7 % | 2 |
| 2 | first byte after a token or poll, us | 15000 | 58 | 2 | 99.6 % | 16 |
| 2 | reply or Reply Postponed, us | 250000 | 21 | 2 | 100.0 % | 16 |
| 2 | token sent again, least / most, us | 18000 / 42000 | 25516 / 26009 | 14 / 8 | 41.8 / 38.1 % | 25507 / 25999 |
| 2 | search poll, least / most, us | 18000 / 42000 | 25997 / 25999 | 2 / 1 | 44.4 / 38.1 % | 25999 / 25999 |
| 2 | from the slot start, early / late, us | -4000 / 6000 | -488 / 1 | 50011 / 50002 | 35.1 / 60.0 % | -496 / -8 |
| 2 | tokens between polls, least / most | 16 / 70 | 50 / 50 | 1 / 1 | 212.5 / 28.6 % | 50 / 50 |
| 2 | tokens to a new master | 300 | 195 | 50006 | 35.0 % | 195 |
| 2 | new master when alone, us | 7000000 | 2873182 | 50004 | 59.0 % | 2872389 |
| 2 | report when alone, us | 600000 | 43270 | 50014 | 92.8 % | 42486 |
| 2 | tokens a report waited | 6 | 4 | 2 | 33.3 % | 4 |
| 2 | tokens ready data waited | 4 | 2 | 1 | 50.0 % | 2 |

No margin is under 25 %; the smallest is 28.6 % (tokens between polls, most, every seed).

Cost of a reference run (least / median / most of 40):

| | Level 1 | Level 2 |
|---|---|---|
| Renode wall s | 7.56 / 7.92 / 8.40 | 14.31 / 16.83 / 19.59 |
| processor s | 13.22 / 13.91 / 14.88 | 26.72 / 31.22 / 35.72 |
| maxrss kB | 731732 / 739802 / 779456 | 831804 / 854946 / 908528 |

## Level 1's reference on a level 2 plan (`bn04-rows`, seeds 1..5)

| Check | Twin | Model |
|---|---|---|
| lost-token, retry, search, new-master, poll-rate, postponed, deferred, sole | FAIL 5/5 | FAIL 5/5 |
| turn | FAIL 5/5 | pass |
| ignores | FAIL 3/5 (seeds 1, 2, 3) | pass |
| frame-check, token, one-frame, poll-answer, reply, outbox, frame-gap, run-completes | pass 5/5 | pass |

The node passes its token to the dead successor every time it holds it; the ring stands until a
model master's slot (20 `EV regen` in each run of 26 s). `turn` and `ignores` are the twin's: the
level 1 node reads a slow point for 300 ms in the only thread and then sends the data, long after
the requester gave up (seed 1: request 821474, data 1121504, after a noise poll). The model's level 1
node reads it in no time (data at 821508), so the model's side is wrong there.

## Accepted and tolerated rows (seeds 1 and 2; `bn04-rows`, `bn04-waits`)

All 11 rows pass every check on both seeds, twin and model: level 1 `poller_1ms`, `waits_10ms`,
`drop_25ms`, `drop_90ms`; level 2 `relative_waits`, `postpones_all`, `gap_descending`,
`regen_by_token`, `sole_polls_300ms`, `wait_20ms`, `wait_38ms`.

Where the second token and the search polls land, us (least..most, both seeds):

| Row | Token sent again (n=4) | Search poll (n=46) |
|---|---|---|
| `wait_20ms` | 19634..19998 (model 19503..19881) | 19998..19999 (19999) |
| `wait_38ms` | 37990..38009 (37522..37611) | 37997..37998 (37999) |
| `relative_waits` | 30353..30497 (30022..30381) | 30498..30499 (30499) |

`waits_10ms` as a plain `k_msleep(10)` before each frame is **not** accepted: frames queue behind the
sleep and the token is used after 17 to 18 ms (`bn04-rows`: `token` on seed 1; `turn`, `token`,
`poll-answer` on seed 2). The row is the model's: each frame acted on 10 ms after its own end.

## Wrong rows (seeds 1 and 2, `bn04-wrong`)

| Row | L | Failed checks, twin | Model |
|---|---|---|---|
| `header_unchecked` | 1 | turn ignores | same |
| `stale_value` | 1 | reply frame-gap | same |
| `hangs_on_bad_data` | 1 | s1: poll-answer reply outbox frame-gap; s2: the same and one-frame | same |
| `sleeps_20ms` | 1 | turn token poll-answer reply outbox ignores frame-gap | turn token poll-answer frame-gap |
| `no_regen` | 2 | lost-token | same |
| `answer_ignored` | 2 | token lost-token new-master poll-rate postponed deferred sole | same |
| `search_stops` | 2 | outbox lost-token search poll-rate postponed deferred sole | same |
| `one_deferred_slot` | 2 | deferred | same |
| `sole_never_polls` | 2 | sole | same |

`sleeps_20ms` differs for the reason of `waits_10ms`: the C row sleeps in the loop, so the delays add
up (seed 1: the token passed at 409506 after station 6 had already passed on at 394186, `turn`; a
report sent at 676007 without the token, `outbox`), while the model delays each frame 20 ms on its
own. The twin's side is what such a loop does; both fail the named check `token`.

The second risk is real on the twin as in the model: one missing piece (`answer_ignored`,
`search_stops`) fails seven checks at once, so the statement has to say which check to read first
(`new-master`, `search`).

## Typed lines from the starter (`factory/personas/pace.py`'s `typed_lines_by_file`)

| File | Level 1 (from `firmware/`'s stubs) | Level 2 (from level 1's reference and two stubs) |
|---|---:|---:|
| `src/tk_frame.c` | 89 | 5 |
| `src/turnkeeper.c` | 70 | 181 |
| sum (gate: under 250; level 2 at least 60) | 159 | 186 |

Level 1 is under 220, so the two check-value functions stay the student's.

| Level 1's reference holds | Level 2's adds |
|---|---|
| one CRC loop for both checks; the builder | `tk_next_address`, `tk_slot_us` |
| the receive machine: 60 ms drop, hunt for `55 FF`, header check, long frames counted through, data check | a state (idle, token sent, poll sent, poll heard, alone) and one absolute wait to a tick for each: 26 ms, 20 ms alone, or the slot |
| blocking on the queue; poll, token and request for us, nothing else | one retry of the token, then the search upwards; a full round means alone |
| one queued report a token, then the token to the successor told at the start | a maintenance poll every 50 tokens through the gap, upwards; alone, a poll every 9th turn |
| a fast point read and answered at once | Reply Postponed, two reader threads, a queue of answers that go before reports |

## Host suite (`bash firmware/tests/run.sh`)

Cases: `tk_header_crc` 3, `tk_data_crc` 3, `tk_frame_build` 4, `tk_rx_byte` 8, `tk_next_address` 3,
`tk_slot_us` 3: 24 at level 2, 18 at level 1. Stubs: all red (0 of 24). References: all green.
