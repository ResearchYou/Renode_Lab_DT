# TurnKeeper: SPEC delta bn08 (level 1 slow point built, host side)

What holds of bn07's delta with the reviewer's D1/D2 corrections, the changes of D3 to D6, the
two questions D9 answered by the model, and what bn09 still owes. No pod, build or flight in
this step. The worker wrote the prediction, the model and the firmware commits; everything after
them was read in full, corrected and committed by the reviewer.

## Reviewer's corrections before the commit

- `reference/firmware-l1/src/tk_frame.c` is as before bn08: the level 1 reference holds no level 2
  stubs. Level 2's starter is the level 1 reference plus the two stubs in `tk_frame.c`, as it was;
  its `turnkeeper.c` is byte-equal to the level 1 reference's. Typed lines: 174 and 161.
- The statements keep their tables (the worker had turned them into lists to meet a line limit of
  the brief; the limit now exempts table rows). The changes were applied by hand to the old text.
- Level 2's statement says what the given solution fails (the six new checks), not that it passes
  every level 1 check: the model says so on 50 of 50 plans, the twin has not flown it.
- `outbox_never.patch` dropped the slow answers too; it now drops only the reports, as the model.
- `slow_without_postponed.patch` was the same firmware as `slow_in_bus_thread`; it is now the
  model's row: the reader thread sends the value when the read ends, no Reply Postponed, no token.
- The new and changed patches were rewritten with the line numbers of their own reference (they
  had level 2's and applied by offset). 74 of 74 patches apply.
- D10 below: a defect of the judge found by D9's question (a), repaired with a test.

## D1: one deferred limit of 6 at both levels

`trusted/model/bus.py` now has one constant:

    V_OUTBOX_TOKENS = 6          # tokens received that may pass with a report waiting (counted)
    V_DEFERRED_TOKENS = 6        # and with a slow answer ready, both levels (counted; bn08 D1)

`V_DEFERRED_TOKENS1 = 3` is removed, and `evaluate` uses `V_DEFERRED_TOKENS` at both levels. So
bn07 Q2's derived limit 3 no longer holds: the reference's worst `deferred_tokens` stays 2, and
the margin becomes (6 - 2) / 6 = 66.67 %. The statements say one sentence for both:
"At most six of your tokens may pass while a report is queued or a slow answer is ready; which
of the two goes first is yours to choose" (level 1; level 2 names the number with R14 and R15). All 27 wrong
rows of level 1 still fail at seeds 1 and 2 on the new plan (tests/test_bn08.py). The old-plan
level 2 comparison of tests/test_bn07.py still has 82 runs compared, 0 differ.

## D2: `report_first` accepted at both levels

Model: `send_data` tries the outbox before a ready deferred answer when `report_first` is set;
`report_first` is in `ALTS1` and `ALTS2`. It passes 400 of 400 level-1 seeds (1..200 and
50001..50200) with worst `deferred_tokens` 4, and 200 of 200 level-2 seeds (1..200). As C:
`reference/alternatives-l1/report_first.patch` and `reference/alternatives-l2/report_first.patch`
try `tk_outbox_get` first in `send_queued`. `tests/test_bn08.py` holds these counts.

## D3: firmware

`reference/firmware-l1/src/turnkeeper.c` gains the slow point from `reference/firmware-l2/src/
turnkeeper.c`: `struct asked`, the two queues (4 entries each), `reader` and the two
`K_THREAD_DEFINE`s, `send_queued` with a deferred answer before a report, and the slow branch of
`request`. `levels/2/firmware/src/turnkeeper.c` is byte-equal to the new level 1 reference;
level 2's `tk_frame.c` is the level 1 reference's plus the two level 2 stubs (see the corrections).
`reference/firmware-l2` is unchanged (`git diff 932ae775 HEAD -- reference/firmware-l2` is
empty). Level 1's starter (`firmware/src/turnkeeper.c`) changes only its stub comment to name
the slow point; no harness-owned file changes (the same `prj.conf` and `main.c` already run the
reader threads at level 2). Host suites: level 1 starter 0 of 18, level 1 reference 18 of 18,
level 2 starter 18 of 24, level 2 reference 24 of 24. Typed lines by `pace.typed_lines_by_file`:
new level 1 = 174, new level 2 = 161 (both inside 60..250; bn07's arithmetic said 181 and 152).

## D4 and D5: statements, hints, table, budgets

- Level 1 statement: R14 and R15 (with the limit 6), the reading order with `postponed` and
  `deferred` after `reply`, the three fairness sentences (broadcast address 255 draws nothing;
  a queued report is sent before the token is passed; R9 accepts any threshold from 20 to
  90 ms), and the D1 sentence. Level 2 statement: R14/R15 named as level 1 requirements that
  still count with 6, and its starter handles the slow point: with only the two new functions
  it fails the six new checks. No line outside a table is longer than 110 characters.
- `docs/hints-l1.md` gains the three Q7 hints as Hints 10 to 12 (the deferred hint says "for
  example" before the order), the old sleep hint becomes Hint 13. `docs/hints-l2.md` drops the
  slow-point hints and has 8 hints.
- `trusted/tools/table.py`: `postponed` and `deferred` move to level 1 (weight 3 each);
  `deferred`'s expected text says at most 6 tokens. Level 1 points are 38 = 32 + 3 + 3 (the
  bn07 Q6 sum of the table's weights); level 2 stays 55. `scenario.yaml` lists the 16 level 1
  checks and the 22 level 2 checks in table order; the baselines stay
  `1: [build, trusted-inputs]`, `2: [build, trusted-inputs]` (measured in bn05/bn06: the level 1
  starter is still the two stubs; the level 2 starter is red on the six new host-suite cases).
- `trusted/tools/grade.py`: `CPU_BUDGET_S = {1: 40.0, 2: 100.0}`. Level 2's 100 s is three
  times `cycle_compare`'s 32.1 s = 96.3 s rounded up; level 1 stays 40 s until it is measured on
  the new image. Wall time of a run stopped at 100 processor seconds: estimated 100 to 120 s from
  bn06's `never_sleeps_yield` row (59 s of Renode for 60 processor seconds, 18 s of build), inside
  the 290 s `EVAL_LIMIT_S`; not measured.
- `tests/test_statements.py` checks the statements' numbers against `bus.py`'s constants
  (`REPLY_LIMIT`, `USE_LIMIT`, `SLOW_READ`, `V_OUTBOX_TOKENS`, `V_DEFERRED_TOKENS`, `KEEP_GAP`,
  `DROP_GAP`), the D1 sentence at level 1, the 110-character limit outside tables and the 60..250 typed
  lines per level. `tests/test_grade.py` checks the 38/55 point sums and the model check sets.

## D6: rows, EXPECTED, alternatives, tests

`[level 1]` gains, as patches on the new level 1 reference: the four moved rows
(`deferred_never`, `deferred_without_token`, `one_deferred_slot`, `slow_without_postponed`, now
in `trusted/mutations/l1/`, removed from `[level 2]` and `l2/`; the last one rewritten) and the
three new rows (`slow_in_bus_thread`, `deferred_reuses_first`, `deferred_plus_report`). Their
lines in EXPECTED carry their source: model verdicts at seeds 1 and 2 (always = both,
sometimes = one), plus bn06's twin notes for the moved rows (in the note= of each row). The
existing level 1 rows whose model verdict on the new plan at seeds 1 and 2 differs (8 of 20)
get their new line, with the old line in the report. `trusted/mutations/EXPECTED`:
`deferred_never` always=deferred; `deferred_without_token` always=deferred sometimes=turn;
`one_deferred_slot` always=deferred; `slow_without_postponed` always=deferred,postponed,turn;
`slow_in_bus_thread` always=deferred,poll-answer,postponed,turn sometimes=ignores,one-frame;
`deferred_reuses_first` always=deferred; `deferred_plus_report` always=one-frame. Level 1
alternatives: `single_reader`, `postpones_all` and `report_first` join the four old ones (7
patches); `reader_per_request` has no C patch because the new reference already has two reader
threads and reads both pair requests at once, so it differs in no behaviour (the model option
stays in `ALTS1`). Level 2 alternatives gain `report_first` (12 patches). `tests/test_mutations.py`
now takes 27 level 1 model mutants and 8 model alternatives minus `reader_per_request` at level 1,
and 16 level 2 mutants plus the two tolerated rows (23 patches) and `ALTS2` plus `single_reader`
(12 alternatives); the bn07 model-only exceptions are gone. All patches apply with `patch -p1 --dry-run`: level 1 39 of 39
(32 mutations, 7 alternatives), level 2 35 of 35 (23 mutations, 12 alternatives); the 19
patches that touch `tk_frame.c` compile as host objects.

## D9 answers from the model

- **Q-a**: at level 2, `report_first` together with `single_reader` violates `deferred` at one
  seed in 1..200: **seed 8**. The two slow requests of the pair are both point 227 (tags 8 and
  9), arriving at 11705506 and 11712302; the first gets Reply Postponed at 11705522 and the
  second at 11712318. With one reader the first read finishes at 12006019 (`READ 227 24035`),
  its deferred answer goes at 12054414 after the token at 12054398; the second read only starts
  then and finishes at 12306516 (`READ 227 31954`), and its answer goes at 12316970 after the
  token at 12315134. The evaluator's `deferred` check takes for each request the first `READ`
  of its point at or after the request time, so for the second request it takes 12006019 (the
  first request's read) instead of 12306516: it counts 20 tokens of the node between
  12006019+15 ms and 12316970 (tokens from 12054398 to 12316954) and fails at most 6. The
  firmware is right (each answer follows its own read and is sent on the next token); the
  count is at fault for not matching the READ to the request when two requests share a point.
  The worker changed nothing; the reviewer's check and repair are D10.
- **Q-b**: `postpones_all` at level 1 has a queued report waiting 6 of 6 tokens on one of the
  400 seeds: **seed 37** (outbox_tokens worst 6, deferred_tokens worst 3, verdict pass). bn09
  flies this row.

## D10 (reviewer): each READ belongs to one request

Checked by the reviewer on the model: at level 2, seed 8, `single_reader` ALONE failed `deferred`
(20 tokens counted), and it is an accepted row of the table. The pair's two requests ask for the
same point on 2 of level 2's seeds 1 to 400; level 1's draw gives the pair distinct points. So a
right node with one reader failed about one level 2 run in 200 on `bn06-l2` as well (the model's
verdict; that image did not fly seed 8). Repair in `evaluate`: a postponed request is counted from
the first READ of its point that no earlier request has taken. After it: seed 8 passes for
`single_reader` with and without `report_first`; 129 wrong-row runs (both levels, seeds 1, 2, 8)
are all still caught; 1,320 accepted-row runs (both levels, seeds 1 to 60) all pass; the old-plan
comparison of level 2 is still 82 runs, 0 differ. Test:
`test_two_slow_requests_for_one_point_are_each_counted_from_their_own_read`.

## Predicted and found

- Predicted typed lines 187/161; found 187/161 with the stubs in the level 1 reference, 174/161
  after the reviewer's correction (both 60..250).
- Predicted 8 of 20 existing level 1 rows change line; found exactly those 8.
- Predicted the twin's worst `deferred_tokens` 2 and `outbox_tokens` 3 at seeds 1 and 2 equal
  to the model's; the model at seeds 1 and 2 gives deferred 0..2 and outbox 0..3; the twin
  run is bn09's work so the twin numbers are **not measured** here.
- Predicted 2 or 3 of the seven new/moved rows would differ on the twin; not flown here, so
  that remains predicted (the model's verdicts for the seven are in EXPECTED).
- Predicted processor seconds about 10..11 (L1) and 16..19 (L2); not measured here (no pods).

## Not done (in bn09's order)

1. Build images `renode-lab/turnkeeper:bn08-l1`, `bn08-l2` from the reviewer's commit (clean
   tree, `git archive` export, no `.git-credentials`); tags bn08-l1/l2 never rebuilt.
   Fly the level 1 reference with only the two level 2 functions written at level 2 (the
   statement's sentence on what the given solution fails).
2. Fly the reference alone at seeds 1 and 2 on both images (full output, `TK_RUN_ANYWAY=1`),
   check margins: deferred/outbox worst, processor seconds against 40/100.
3. Fly level 1's seven new/moved rows and alternatives at seeds 1 and 2 in one batch; run
   `labkit.matrix compare --expected trusted/mutations/EXPECTED --level 1` (rows not flown
   reported as not flown); then the full matrices both levels and the graded rows.
4. Update `docs/margins.json` from the bn08 images (unchanged in bn08), record measured budget
   and docs updates (SCENARIO.md, INSTRUCTOR.md, MEASUREMENTS.md) and the hub's gate.
5. Fly `single_reader` at level 2, seed 8 (D10), and `postpones_all` at level 1, seed 37 (Q-b).