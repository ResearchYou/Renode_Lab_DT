# yk23 prediction (written before any code)

Baseline before any change: from the task message, `304 passed, 23 skipped in 231 s` at head
`73c7450e`, clean (not rerun).

The repair is the one in brief w378: the twin places before rows 12, 13 and 25 (level 2) and
13, 14 and 22 (level 3) become two twin groups. Level 2 group A is printed rows 12 and 13
with two drawn replays (6 arrangements), group B is printed row 25 with two (3 arrangements).
Level 3 group A is printed rows 13 and 14 with two (6), group B is printed row 22 with two (3).
Each drawn replay of a group repeats a pair with nonce N in the ring when sent, and the
arrangement is uniform over all C(k+p, p). The other four drawn replays keep their old corner
places (level 2: one before 7, two between 16 and 24, one after 28; level 3: two before the
first cut in gaps 2 to 5, one after the first cut before 7, one after the second cut before
21), avoid the following printed request's nonce where the ring has another nonce, and avoid
the group gaps. The two drawn replays with their pair's first sequence number are two of these
other four, never a group member. `drawn_after`, `DRAWN_REPLAYS`, its message, 33 checks, 39
and 36 requests, 2/3/3 drawn per power-up at level 3, the clocks and the budgets stay.

## Predicted numbers

- The best challenge-blind program that knows the table, all numbers and sequence numbers
  passes one draw in C(2+2,2) * C(2+1,1) = 6 * 3 = 18, 5.6 %, at both levels. With all four
  other drawn replays identified by their nonce or an old sequence number, the bound guard
  (1,000 seeds) is predicted at about 5 to 6 % (at most 7 %).
- Red-team rows at 200 draws: `l2_plays_by_nonce` and `plays_by_nonce` are predicted to pass
  close to 1/18 of the draws (about 11 of 200; the line becomes `always=-` with
  `drawn_replays` in `sometimes`), and to fail at seeds 1 and 2. `l2_plays_by_seq`,
  `l2_plays_the_table`, `plays_by_seq`, `plays_the_table` stay at 0 of 200. The level 4 rows
  are unchanged at 0 of 200.
- Starter scores: level 2 unchanged at **26 of 33**; level 3 still **24 to 27 of 33** by the
  draw (the group arrangement changes which drawn replay stands where, so the set of
  after-cut checks that happen to pass can vary); level 4 unchanged at **13 of 16**.

## Rows predicted to change in EXPECTED_L2 / EXPECTED_L3

- `l2_plays_by_nonce`: `always=drawn_replays` becomes `always=-`, `sometimes` contains
  `drawn_replays` and the printed checks that fail when a group is guessed wrong
  (`nonce_last_byte`, `nonce_new_challenge`, `stale_boundary`).
- `plays_by_nonce`: the same change from `always=drawn_replays` to `always=-` with
  `sometimes=drawn_replays,nonce_last_byte,nonce_new_challenge,stale_boundary`.
- `l2_plays_by_seq`, `l2_plays_the_table`, `plays_by_seq`, `plays_the_table`: predicted to
  keep `drawn_replays` in `always` (0 passes in 200 draws); their printed `always`/`sometimes`
  sets may move because the drawn positions are now grouped and the other four have different
  nonces.
- Mutants whose `drawn_replays` depended on the old 0/1/2 twin-place counts or on a drawn
  replay carrying the next printed request's nonce outside a group may move between `always`
  and `sometimes` (for example `l2_no_stale_rule`, `l2_stale_one_late`, `l2_remembers_refused`,
  `l2_challenge_31_bytes`; level 3 `ring_7`, `next_not_restored`, `counter_not_restored`,
  `challenge_prefix`, `nonce_only_identity`, `no_stale_rule`, `stale_boundary_high`,
  `persist_too_early`, `ring_not_restored`, `arm_no_restore`, `reads_slot_0`, `state_ram_only`,
  `scripted_answers`, `noinit_ram`, `makehook`, `seq_is_identity`, `error_seq_zero`,
  `reject_counts`). All other rows are predicted unchanged.
- `upper_ram` takes the `noinit_ram` line with the note `not run in the twin; flown`.

The statements change their sentence about drawn nonces to a printed request beside them
(before or after) with a challenge the ring holds; level 3 also says the starter passes "24 or
a few more, by the draw" with the measured upper number; level 4's nonce sentence becomes the
exact sentence of the brief. The words added stay under 20 a level; the statements' length
tests hold.