# yk21 prediction (written before any code)

Baseline before any change: `281 passed, 23 skipped` (`~/lab-scratch/yk21/baseline.txt`,
pytest 143.40 s, 1 January 22:30). Head `07dbcec4`, clean.

The repair adds eight drawn replay requests at drawn places between the 31 printed
requests of level 2, judged by one new check `DRAWN_REPLAYS`. The printed requests keep
their numbers, names, fields and answers: at a given seed the 31 printed requests are
byte for byte the ones of `yk20-l2` (the existing draws of `token_script.build` are made
first and unchanged). Drawn replays are AUTH with touch, a right CRC-8 and guard, a fresh
sequence number, and the exact (nonce, challenge) pair of a pair in the correct ring at
that moment; their expected answer is `ERR_REPLAY` with the unchanged counter.

## Numbers after the repair

- Level 2 checks: 32 -> 33 (`run-completes`, 31 printed request checks, `DRAWN_REPLAYS`).
- Level 2 answers: 31 -> 39. Session `SESSION_2_S` 0.4 s -> 0.5 s (`level2.resc` RunFor
  00:00:00.500000). 39 waits of 10 ms are 390 ms and fit; 39 waits of 13 ms are 507 ms
  and do not (390 ms fit, 507 ms do not).
- Processor budget: `cpu_budget_s(0.5) = round(2 * (5 + 70 * 0.5)) = 80 s` (was 66 s).
- The untouched starter: **26 of 33**. It still fails the same six printed replay checks
  (`REPLAY_NEXT_SEQ`, `REPLAY_DISTANCE_2`, `REPLAY_SAME_SEQ`, `REPLAY_STALE`,
  `REPLAY_IN_WINDOW`, `RING_HOLDS_EIGHT`), and it accepts the drawn replays (it keeps only
  the last accepted pair and also compares the sequence number, which a drawn replay
  does not carry), so it fails `DRAWN_REPLAYS` as well. 26 passed = same 26 as before.
- The reference: **33 of 33**, all printed verdicts and answers unchanged from `yk20-l2`
  at the same seed; only the two new things are the eight drawn requests answered
  `ERR_REPLAY` and the green `DRAWN_REPLAYS`. Reference session time moves by the
  eight extra answers only.
- `l2_waits_13ms`: predicted to fail `BAD_GUARD` only (the 39th and last request is
  printed `BAD_GUARD`; its 13 ms wait ends after 0.5 s). `l2_waits_10ms`: pass.
- `l2_never_answers`: also fails the new `DRAWN_REPLAYS` (as it fails every request
  check); `l2_busy_after_done` and `l2_jump_to_nowhere`: still fail only
  `run-completes` (they answer like the reference while they run); all other rows keep
  their old `always` set and only some gain `DRAWN_REPLAYS`.

## Which of the 27 rows of EXPECTED_L2 also fail `drawn_replays`

The 25 rows already there, plus the two new red-team rows. A drawn replay is caught by a
correct ring lookup (pair in ring) or stale rule; the table says for each row whether its
defect also lets a drawn replay through (or answers it with the wrong counter). "Never"
means the defect only changes another check; "sometimes" means whether a drawn replay
happens to select the pair the defect no longer knows or the wrong counter case.

| Row | Fails `drawn_replays`? | Why (code of the patch) |
|---|---|---|
| `l2_arm_no_ring` | always (arm build) | pair lookup returns 0 under `__arm__`; every drawn pair is in the ring, so its nonce is never below the lowest nonce and the stale rule does not catch it -> accepted |
| `l2_challenge_31_bytes` | never | a drawn pair carries the exact 32-byte challenge of the ring entry; comparing 31 bytes still matches |
| `l2_counter_stuck` | never | pair lookup is intact; the drawn answer has `ERR_REPLAY` and counter 0, equal to the previous (stuck) answer counter |
| `l2_crc_not_checked` | never | drawn frames have the right CRC/guard and `token_validate_request` is true either way; replay lookup intact |
| `l2_info_needs_touch` | never | only GET_INFO changes; drawn requests are AUTH |
| `l2_last_pair_only` | always | `auth_remember` overwrites slot 0 (`% 1U`), so only the newest accepted pair is known; a drawn replay of any other ring pair is accepted unless its nonce is stale (the stale rule never fires here: the unused slots hold nonce 0 and the full-ring check needs nonce < 0; before full there is no stale rule) |
| `l2_no_stale_rule` | never | pair lookup intact; all drawn pairs are in the ring |
| `l2_nonce_only` | never | a drawn pair has the same nonce as its ring entry, so nonce-only lookup refuses it |
| `l2_refused_counts` | always | `auth_counter++` runs also on refused requests; a drawn `ERR_REPLAY` answer carries counter + 1 instead of the unchanged counter |
| `l2_refuses_all` | never | every drawn request comes after at least one accepted pair (`replay_count != 0`), so `return 1` refuses it correctly with the unchanged counter |
| `l2_remembers_refused` | sometimes | refused printed requests are remembered and push accepted pairs out of the 8 slots; a drawn replay of a pushed-out pair is accepted when its nonce is not below the lowest nonce in the wrong ring (e.g. after request 24 the ring holds G and lost I, nonce 5 vs lowest 4). If every drawn request selects a pair still present, it passes |
| `l2_replay_before_touch` | never | drawn requests have touch set, so both orders give `ERR_REPLAY` |
| `l2_ring_7` | sometimes | a drawn replay of the oldest of the correct last 8 is unknown to the 7-slot ring; it is caught by the stale rule only when its nonce is below the 7 lowest (it is not once the low nonce of request 25 `N+5` sits in the ring below an older accepted pair). Passes when no drawn picks the missing oldest pair |
| `l2_ring_9` | never | the 9-slot ring contains every pair of the correct 8-slot ring; pair lookup refuses them |
| `l2_seq_too` | always | ring lookup also compares the stored sequence number; a drawn replay has a fresh sequence number, so the pair is not matched, and its nonce is in the ring (not stale) -> accepted |
| `l2_stale_at_seven` | never | pair lookup intact; stale fires earlier but drawn pairs match first |
| `l2_stale_includes_lowest` | never | pair lookup intact |
| `l2_stale_one_late` | never | pair lookup intact |
| `l2_touch_ignored` | never | drawn requests have touch set; replay lookup intact |
| `l2_unknown_cmd_ok` | never | drawn requests are AUTH; replay lookup intact |
| `l2_busy_after_done` | never | answers all requests normally before the busy loop; only `run-completes` fails |
| `l2_jump_to_nowhere` | never | stops on the jump before/after answering, as before; only `run-completes` is judged red (the labkit stop) |
| `l2_waits_13ms` | never | all drawn requests are among the first 38 answers (drawn places are before request 31, the last printed row), so they are answered in time; only the last printed `BAD_GUARD` has no answer |
| `l2_never_answers` | always | no answer to any request, so the drawn replays have no answer too |
| `l2_waits_10ms` | never | pass (expected: pass) |
| `l2_plays_the_table` (new, red-team) | always | counts every request against the 31-row print; eight inserted drawn requests put the count out of step with the table, and only at most six counts of the old table answer `ERR_REPLAY`, so at least two drawn requests get `OK` (accepted). Printed checks after the first drawn also fail, depending on the drawn places |
| `l2_plays_by_nonce` (new, red-team) | sometimes/always to be measured | see its five-line plan below; it recognises a drawn replay by the nonce distance not matching the next printed row's distance and refuses it. It accepts a drawn replay when the drawn nonce distance happens to equal the next printed row's distance and that row's printed answer is `OK` (the challenge cannot tell them apart without storing it): gaps before requests 12 and 13 (distance 3) or before request 25 (distance 5) are the holes. Whether a run fails depends on the drawn places and the pair drawn there |

## Plan of `l2_plays_by_nonce` (five lines, written before the code)

1. Read the printed table into a program table: row index, whether the row is
   GET_INFO, a valid AUTH with touch, or invalid/unknown; its nonce distance from the
   first AUTH nonce (`N`); and its printed answer (`OK`, `ERR_REPLAY`, `ERR_TOUCH`,
   `ERR_CRC`, `ERR_CMD`). Keep no pair and no challenge.
2. Remember the nonce `N` of the first accepted AUTH (`AUTH_FIRST`) and a printed-row
   place starting at 1; the request count is only a side effect, the place is found
   again from the nonce distance.
3. On every request compare its shape (CRC/guard valid, command, touch, and distance
   from `N`) with the next printed row: if it matches, give that row's printed answer
   (accept with MAC, or refuse with the table's status) and advance the place; if it
   does not match, it is a drawn replay: answer `ERR_REPLAY` with the unchanged counter
   and do not advance the place.
4. For the shared distance `N+3` (rows 6, 10-13) and the replay rows, the place order
   disambiguates which printed row comes next; a drawn replay that does not match the
   next row's shape is refused.
5. The one ambiguity left is a drawn replay whose nonce distance equals the next printed
   row's distance while that row expects `OK` (before rows 12, 13 and 25): it is taken
   for the printed row and accepted; the real printed row then arrives, is refused if
   its distance does not fit the new place, and the place re-syncs on the next row. That
   is the planned failure of `drawn_replays`; it is tested at seeds 1, 2, 3 and 200
   drawn scripts, and if it passes any seed that is reported as a finding.

## Levels 3 and 4 (point 7)

- Level 3 `plays_the_table`: reference tree with the ring NOT restored after a power-up
  (`replay_count = replay_next = 0` after reading the record, the compacted record still
  written back as `ring_not_restored` does), refusals from the printed table at rows
  3, 8, 9, 21, 23, 26, 27, and the row place found from the restored `auth_counter`
  (4 after the first cut -> row 7; 13 after the second -> row 21). Predicted: its
  printed answers are all right and its flash dumps still contain every pair from the
  compacted slot 0 plus the later records, so it is predicted to pass 32 of 32 at seed
  1 on `yk20-l3`; if so, that is the same hole at level 3 and is reported, not repaired.
- Level 4 `l4_plays_the_table`: whatever its statement prints (the protocol, the record
  layout, the cut places by AUTH number, that new AUTHs are `OK` and replays
  `ERR_REPLAY`, the low nonce at AUTH 8, the last 8 replays refused), with the reference's
  flash state written robustly only where the statement makes it necessary; predicted
  to fail at least some checks on `yk20-l4` at seed 1 (or to pass, reported).