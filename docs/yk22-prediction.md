# yk22 prediction (written before any code)

Baseline before any change: `288 passed, 23 skipped in 163.05s (0:02:43)` (1 January 23:20,
`~/lab-scratch/yk22/baseline.txt`, `EXIT=0`, head `d78b1a58`, clean).

The repair is the one in brief w374: sequence numbers count over all requests (levels 2 and 3),
two drawn replays carry their pair's first sequence number, twin places before the printed rows
that accept a nonce already in the ring (level 2: 12, 13, 25; level 3: 13, 14, 22), level 3
gets the same eight drawn replays with fixed counts 2/3/3 per power-up and 0.25 s power-on,
level 4 gets eight new AUTHs with a nonce the ring already holds and drawn replay places. The
statements, hints and numbers follow. The predictions below are fixed now; the measured twin
tables and the Renode batches are compared with them later.

## Predicted numbers

- Level 2: 33 checks and 39 answers stay; 0.5 s and budget 80 s stay.
- Level 3: 33 checks (32 + `DRAWN_REPLAYS`); power-on 0.25 s for 17 requests in the longest
  power-up (1.25 * (10 ms * 17 + reference) fits 250 ms); 17 * 14 ms + reference exceeds
  250 ms, so `15 ms is too long`; budget `cpu_budget_s(0.75) = round(2 * (5 + 70 * 0.75))`
  = 115 s (was 94 s). `waits_15ms` stays the nearest too-slow mutant (15 ms still too long).
- Level 4: 118 new AUTHs, 49 replays, 167 requests, 13 cuts, 16 checks and 2.5 s stay.
- Starter scores predicted: level 2 **26 of 33** (the same 26 checks, `DRAWN_REPLAYS` red);
  level 3 **23 of 33** (the same 23 checks, the six after-cut requests and three flash checks
  and now `DRAWN_REPLAYS` red); level 4 **13 of 16** (the same three cut checks red, the
  re-used nonces and drawn replay places are handled by the correct ring/stale code).

## Level 2 (`EXPECTED_L2`)

The drawn requests still repeat a pair in the ring, now two of them at drawn twin places with
the nonce of the next printed request, and the sequence numbers are those of the whole script
(so the old "fresh, unused sequence number" defect disappears, and two drawn requests repeat
the sequence number of the request that first sent their pair).

Rows whose `drawn_replays` prediction changes:

| Row | Old `drawn_replays` | Predicted now | Why |
|---|---|---|---|
| `l2_plays_by_nonce` | sometimes (passed 162/200) | **always** | a non-zero twin combination is drawn every run; at a twin place the drawn nonce equals the next printed row's nonce (rows 12, 13, 25 expect `OK`), so without a challenge it is accepted as that row and `DRAWN_REPLAYS` fails in every draw |
| `l2_plays_by_seq` (new) | - | **always** | it counts the printed table and treats a request whose sequence number is not the next one as drawn; since sequence numbers now count over all requests, every drawn at a normal place carries the next sequence number and is taken for a printed row; the two old-sequence drawn and row 8's shared sequence break the rest |
| `l2_ring_7` | never | sometimes | a twin-place drawn pair may be the oldest of the correct 8 that the 7-slot ring lost; it is then accepted unless the stale rule catches its nonce (it usually does not when another lower nonce is in the 7-ring) |
| `l2_arm_no_ring` | always | always | no ring under `__arm__`; every drawn pair is accepted; printed checks stay as before, now also the twin-place acceptance changes the wrong ring per seed |
| `l2_last_pair_only` | always | always | only slot 0 remembered; every drawn of another pair is accepted (and the twin pairs are not slot 0) |
| `l2_refused_counts` | always | always | `ERR_REPLAY` answer raises the counter |
| `l2_seq_too` | always | always | it compares the stored sequence number with the request's; six of the eight drawn carry the new sequential number, which differs from the stored printed number, so they are accepted; printed failures stay |
| `l2_remembers_refused` | sometimes | sometimes | refused rows remembered push pairs out; a drawn replay of a lost pair is accepted. Twin places can pick the lost old challenge too |
| `l2_no_stale_rule`, `l2_stale_one_late` | sometimes | sometimes | they accept row 24 (`G`) and shift the ring; a later drawn of the pushed-out pair is accepted |
| `l2_challenge_31_bytes` | sometimes | sometimes | it refuses printed `NONCE_LAST_BYTE` (row 13), so its ring lacks that pair; a drawn of it is accepted later |
| `l2_counter_stuck`, `l2_crc_not_checked`, `l2_info_needs_touch`, `l2_nonce_only`, `l2_refuses_all`, `l2_replay_before_touch`, `l2_ring_9`, `l2_stale_at_seven`, `l2_stale_includes_lowest`, `l2_touch_ignored`, `l2_unknown_cmd_ok` | never | never | the defect does not change the right `ERR_REPLAY`/unchanged-counter answer to a drawn pair (nonce-only still refuses the shared nonce; the 9-ring contains the 8-ring; CRC/touch/command paths are not hit) |
| `l2_waits_13ms`, `l2_waits_10ms`, `l2_busy_after_done`, `l2_jump_to_nowhere`, `l2_never_answers` | as before | as before | clock/end rows unchanged; `l2_never_answers` still has every request check red including `drawn_replays` |
| `l2_plays_the_table` | always | always | it counts requests against the 31-row table; drawn rows still put it out of step |

`always` becoming `sometimes`: `l2_plays_by_nonce` moves to `always` (the opposite direction);
no `always` row is predicted to become `sometimes` at level 2, except possibly `l2_arm_no_ring`
losing a printed check if the drawn acceptances change its ring (its `drawn_replays` stays
always). `l2_plays_by_seq` is new: predicted `always=drawn_replays`, with printed checks
`sometimes` depending on where the drawn requests put it out of step.

## Level 3 (`EXPECTED_L3`)

Level 3 gets the same eight drawn requests, judged by one new check `DRAWN_REPLAYS` (33
checks). The fixed counts put 2 before the first cut, 3 between the cuts and 3 after the second;
at least one drawn after each cut repeats a pair accepted before that cut (before printed 7 and
before printed 22). Therefore every mutant that loses the whole ring or refuses at the wrong
place after a cut can also fail `drawn_replays`.

Rows predicted to gain `drawn_replays` (other columns unchanged unless named):

- **always**: `ring_not_restored`, `arm_no_restore`, `reads_slot_0`, `state_ram_only`,
  `other_sector`, `persist_too_early`, `upper_ram`, `scripted_answers`, `noinit_ram`,
  `makehook` - all lose or misplace the restored ring/counter after a cut, and the drawn
  request before the first accepted request after each cut repeats a pre-cut pair;
  `reject_counts`, `error_seq_zero`, `seq_is_identity`, `ring_7`, `ring_9`, `nonce_only_identity`,
  `challenge_prefix`, `no_stale_rule`, `stale_boundary_high`, `stale_boundary_low`,
  `stale_when_not_full`, `auth_always_replay`, `counter_stuck`, `next_not_restored`,
  `replay_before_touch`, `cmd_before_crc`, `crc_not_checked`, `guard_not_checked`,
  `info_needs_touch`, `touch_not_required`, `unknown_cmd_ok`, `arm_replay_open`, `arm_in_place`,
  `erase_every_auth`, `erase_every_fifth`, `in_place`, `auth_always_replay` where the defect
  refuses/answers a drawn pair wrong deterministically; the twin places repeat the nonce of a
  printed accepted row, so a nonce-only program (`nonce_only_identity`) still refuses it, but
  `challenge_prefix` compares 31 bytes so also refuses the exact drawn challenge - their
  `drawn_replays` is predicted **never**, not always.
- **sometimes** (the defect catches only a drawn that selects the affected pair or falls after
  a specific cut): `counter_not_restored` (the ring is restored; its counter 0 makes the drawn
  `ERR_REPLAY` answers consistent, so it can pass `drawn_replays`; predicted never/sometimes
  depending on whether the first drawn after a cut is accepted wrongly), `ring_7` (a drawn of
  the missing oldest pair), `challenge_prefix` (never unless the missing last byte pair is
  drawn), `stale_boundary_low` (still `stale_boundary` always; drawn never), `stale_boundary_high`
  (never), `no_stale_rule` (pair lookup still catches every drawn, so `drawn_replays` never;
  old `replay_stale`, `ring_holds_eight` stay always), `stale_when_not_full` (never).
- **unchanged and never**: `challenge_prefix`, `nonce_only_identity` (pair lookup or nonce
  match still refuses drawn), `info_caps_missing` (GET_INFO only), `info_needs_touch`,
  `touch_not_required`, `replay_before_touch`, `cmd_before_crc`, `unknown_cmd_ok`,
  `crc_not_checked`, `guard_not_checked` (drawn frames are valid AUTH with touch), `ring_9`
  (contains the 8-ring), `stale_when_not_full`, `stale_boundary_low/high` (pair lookup first),
  `in_place`/`arm_in_place` (flash only), `erase_every_auth`/`erase_every_fifth` (flash wear
  only), `info_caps_missing`, `next_not_restored` (ring order only; but drawn before a cut with
  full ring repeats a pair still in ring, so `RING_ORDER` logic is not tested by drawn unless
  stale; predicted `drawn_replays` never).
- New rows: `plays_by_nonce` and `plays_by_seq` are predicted to fail `drawn_replays` at every
  one of 200 twin draws (`plays_by_nonce`: a twin place repeats the next accepted row's nonce,
  so its table accepts the drawn pair as that row; `plays_by_seq`: the sequence numbers now
  count over all requests, so it cannot tell drawn from printed). `plays_the_table` (kept) is
  predicted to fail `drawn_replays` always too, with more printed checks failing because the
  drawn places shift its request count.
- `always` becoming `sometimes`: the mutants whose only new failure is `drawn_replays` and
  whose defect only catches some drawn selections are predicted to become `sometimes`:
  `ring_7` (if the drawn picks the missing pair), `l3_plays_by_nonce`/`plays_by_seq` stay
  always, `challenge_prefix` stays never, `counter_not_restored` stays always
  (`low_nonce_not_full`, `replay_stale`) and its `drawn_replays` is predicted never; the clock
  rows keep `waits_15ms: always=auth_109,...` and `never_answers` gains `drawn_replays`.
  Deterministic rows keep their old `always` sets and gain `drawn_replays` as a second always.

## Level 4 (`EXPECTED_L4`)

Eight of the 118 new AUTHs now carry the nonce of a pair the ring holds at that moment with a
fresh challenge; the right answer is `OK`. The places of the 35 replays between 41 and 110 are
drawn distinct numbers instead of every odd AUTH, and at least three of the eight re-used-nonce
AUTHs are followed by a replay of a pair with that same nonce before the pair leaves the ring.

- `l4_plays_the_table` (red-team, kept): its `max_nonce` rule treats every re-used nonce (<= the
  highest seen) as a replay and answers `ERR_REPLAY` where the script expects a new `OK`; now
  it fails **`answers` always** (and `low_nonce_seven_pairs` is no longer its only failure
  sometimes; the cut checks that depended on the drawn replay places become sometimes). Predicted
  `always=answers` plus the old cut failures that are deterministic; `cut_*`/`last_eight_refused`
  sometimes because replay places are drawn.
- `l4_plays_by_place` (new red-team): accepts an old nonce after an even AUTH as a new AUTH (no
  replay stood there in the old order) and refuses it elsewhere; it fails `answers` whenever a
  re-used-nonce AUTH stands after an odd AUTH or a drawn replay stands after an even AUTH; at
  drawn replay places this is `always` over 200 draws predicted **drawn in `answers`** every draw
  (the eight re-used nonces are spread over both parities; at least one is after an odd AUTH
  with high probability, but the `answers` check is one combined check so one wrong answer fails
  it in every draw).
- Other rows whose `answers` or cut checks can change because the replay places are drawn:
  `l4_oldest_forgotten` (always=`answers`, `last_eight_refused` stays; `sometimes` gains cut
  checks if a drawn replay is of the forgotten oldest pair),
  `l4_in_place`, `l4_crc_not_checked`, `l4_scan_stops_at_torn`, `l4_last_valid_slot`,
  `l4_no_erase`, `l4_trusts_first_slot`, `l4_torn_slot_reused`, `l4_answers_first` keep their
  `always` sets; `l4_crc_not_checked`'s cut `sometimes` set may shrink or shift because the
  replay places and new AUTH places are drawn; `l4_oldest_forgotten` and `l4_in_place` keep
  `always` containing `answers`; `l4_answers_first`/`l4_always_a_copy` unchanged. Rows whose
  defect depends only on a specific AUTH number or cut place (`l4_oldest_forgotten`,
  `l4_scan_stops_at_torn`, `l4_crc_not_checked`, `l4_in_place`, `l4_last_valid_slot`,
  `l4_no_erase`, `l4_starts_at_torn`/`l4_trusts_first_slot`, `l4_sector_from_header`,
  `l4_erases_both`) can turn an old `always` cut check into `sometimes` only if that check was
  hit by a replay row that is no longer in the same place; predicted: their cut `always` sets
  stay, the replay-dependent checks (`last_eight_refused`, `answers`) stay `always` where they
  were, and new `sometimes` appears only where a replay used to hit a torn slot or a forgotten
  pair at a fixed parity (by name: `l4_oldest_forgotten`, `l4_in_place`, `l4_crc_not_checked`,
  `l4_scan_stops_at_torn`).
- No new check is added. `low_nonce_seven_pairs` still fails only `l4_full_at_seven` (always)
  and the starter passes it.

## Red-team rows at 200 draws (prediction)

All seven rows are predicted to fail in 0 of 200 draws (0 passes wanted): `l2_plays_the_table`,
`l2_plays_by_nonce`, `l2_plays_by_seq`, `plays_the_table`, `plays_by_nonce`, `plays_by_seq`,
`l4_plays_the_table`, `l4_plays_by_place` (the brief counts the two level 2 + three level 3 +
two level 4 as seven; `l2_plays_the_table` and `plays_the_table` and `l4_plays_the_table` are
the kept yk21 rows). If any draws pass, the finding is recorded with its share and why.