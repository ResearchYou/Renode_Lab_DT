# MeterLink lk13: SPEC sections 3 to 6 changed text for level 1

Only level 1 changes. No new constant; the limits of R14 and R15 are those already in
section 3. Level 2's section 3 table, section 4 draw, section 5 checks, weights and verdicts and
section 6 rows are unchanged (D3).

## Section 3, rule table

- Change R14's L column from `2` to `1/2`: the rule and `exact` limit are unchanged, and it is
  now a level 1 rule as well.
- Change R15's L column from `2` to `1/2`: `2 s without a good frame for you: the connection
  is over. Send nothing more; refuse until a new connect`, silent by `2.8 s`, is now a level 1
  rule as well. `T_IDLE = 2000000` us and `V_SILENT = 2800000` us are the same constants.
- The "Free design choices" paragraph already allows the idle timer as a timer or a periodic
  look; a look every 100 ms (`idle_poll_100ms`) is accepted at level 1 too.
- Level 1's rules are R1 to R7, R14 and R15.

## Section 4, stimulus (L1 column)

| In every plan | L1 (end 13.4..14.7 s) |
|---|---|
| connections (windows) | 3 (the old two, then the new connect reuses the second's window and maximum) |
| short reads / long reads | 10 / 0 |
| requests in two frames | 2 |
| damaged check / foreign / cut | 1 / 1 / 1 |
| a request without a connection | 2 (one probe after a disconnect, one after the long silence) |
| lost information frame / lost acknowledgement | 0 / 0 |
| not ready / repeated request | 0 / 1 |
| short silence 1.0..1.4 s / long 3.1..3.5 s | 1 / 1 |

The level 1 plan keeps all its old steps in the old order and inserts:

1. one `dup` directly after the first one-frame read (R14);
2. before the final disconnect, one drawn `LONG_QUIET` read with the reader muted, then a
   `probe` that must be refused, then a connect;
3. directly after that new connect, one read after a drawn `SHORT_QUIET`, which must be
   served.

The reader never loses an answer and never needs the meter to send it again: the long-quiet
answer is received before the reader mutes and stops acknowledging. A level 1 firmware with no
retransmission time-out passes all steps. The order chosen is (3) after the new connect; it
tests that the new association's idle timer is armed and its numbers reset. Putting (3) before
(2) would hide a timer left unarmed after the reconnect; putting it after the connect hides a
timer started only at connect (the check is within 2 s of that connect). The later reads and
the long quiet still catch the connect-only timer.

Plan range: scheduled end 13,150,016..14,437,450 us, stamped end 13.4..14.7 s. The test range
top is 14,500,000 us scheduled (14,800,000 with stamps).

## Section 5, checks and evidence

Add to level 1's checks, with the level 2 ids, texts and weights:

| Check | L | W | Requirements | Reads | Participant can write? |
|---|---|---:|---|---|---|
| `once` | 1/2 | 2 | R14 | dup step, `RX`, `READ` | `READ` only by asking the harness |
| `idle-end` | 1/2 | 3 | R15 | silences, `RX` | its bytes |

Level 1 sums to 27 points (was 22); level 2 stays 43 (44 with `trusted-inputs`). Positive
conditions at level 1: `once` needs an answered read before the dup (and a read answered in the
run); `idle-end` needs a refusal and an answer after the short silence, and a refusal owed after
the long quiet belongs to `idle-end`; a refusal owed after a disconnect stays with `connect`.
`evaluate` fails, never voids, on a firmware that owes the event.

Level 1 "what could hide the wrong behaviour" for the two new checks:

| Check | What could hide it | Prevention | Proving wrong row |
|---|---|---|---|
| `once` | the repeated request is half a two-frame request and yields nothing | the dup follows a one-frame read; no `READ` and no information frame during it, and `R` must not advance | `dup_accepted`, `dup_advances` |
| `idle-end` | a connect right after the silence repairs everything; a timeout too short or never restarted survives | a probe after the long silence must be refused before any connect; a short silence before the long one and after the new connect must be served; silence measured to 2.8 s | `no_idle`, `idle_500ms`, `idle_from_connect`, `idle_keeps_numbers` |

## Section 6, mutants and accepted alternatives

The level 1 mutant list gains six names (the two `arm_` split rows remain, 23 in the model):
`dup_accepted`, `no_idle`, `idle_500ms`, `idle_from_connect`, `idle_keeps_numbers`,
`dup_advances`. Shares are seeds 1..1000; seeds 50001..51000 in parentheses where different:

| Mutant | The change | Named check: share | Caught | Also (share, seeds 1..1000) |
|---|---|---|---|---|
| `dup_accepted` | a repeated request is answered again | `once` 1.000 | 1.000 | reads:1.000 sequence:1.000 split:0.999 (0.996) |
| `no_idle` | never gives the connection up | `idle-end` 1.000 | 1.000 | connect:0.030 (0.028) reads:0.012 (0.009) sequence:1.000 |
| `idle_500ms` | gives up after 0.5 s | `idle-end` 1.000 | 1.000 | ignores:0.884 (0.867) reads:1.000 split:0.884 (0.867) |
| `idle_from_connect` | timer started at connect only | `idle-end` 1.000 | 1.000 | ignores:1.000 reads:1.000 split:1.000 |
| `idle_keeps_numbers` | gives up, then keeps old S and R after the new connect | `idle-end` 1.000 | 1.000 | reads:1.000 sequence:1.000 |
| `dup_advances` | no answer to the repeated frame but counts it in `R` | `sequence` 1.000 | 1.000 | ignores:1.000 reads:1.000 split:1.000 |

`idle_keeps_numbers` and `dup_advances` are not equal to an existing mutant: `idle_keeps_sending`
goes on repeating frames, `dup_accepted` answers again; they stay only at level 1 as listed
above and cause the level 1 `also` columns of some old rows to grow (`once`/`idle-end` added).
Accepted alternatives: add `idle_poll_100ms` (share 1.000 / 1.000), so level 1 has 6
alternatives (7 with `reference`), all passing every seed. The level 1 `silent` row now fails
every check except `run-completes`: `once` and `idle-end` are FAIL too. The two SUMMARY lines
are: seeds 1..1000 level 1 `reference pass 1000/1000, mutants caught on every seed 23/23,
alternatives passing every seed 6/6`; seeds 50001..51000 the same.