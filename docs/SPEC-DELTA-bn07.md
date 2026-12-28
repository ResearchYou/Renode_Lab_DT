# TurnKeeper: SPEC delta bn07 (slow point moved into level 1)

Design only (bn07): host model, plans, judge and tests on the host. No pod, build, image or flown
firmware. Every table below is printed by `python -B tests/bn07_study.py --out
docs/bn07-study-rows.tsv` (its committed output is `docs/bn07-study-rows.tsv`); the Q6 old-model
comparison is row `q6_old` of that file. Decision D1-D5 of the brief are taken as given.

## Q1 The plan of the new level 1

`bus.draw(1, seed)` has six requests: **three fast and three slow**. One slow request is drawn at
`t_slow` in 300..600 ms (the first request slot) with the first extra poll drawn 90..150 ms into
its 300.5 ms read; the other two are one requester's pair at `t_pair` in 4.1..4.4 s (chain
True/False, distinct slow points 0x80..0xEF) replacing the last two old request slots. The fifth
report is queued at `t_pair + 200 ms`: after both pair request frames arrived (worst delay measured
over 400 seeds 140.357 ms) and before their READ (earliest READ offset 303.929 ms). The three fast
requests stay in the old request windows 2..4; the seven noise frames, three keeps, three cuts,
two other polls, four early reports and the final report pair stay in their old windows. The other
two slow points are drawn from 0x80..0xEF (`p2 != p1`).

Guarantees (predicate in `tests/bn07_study.py:guarantees`, also `slow_guarantees` in
`trusted/model/test_bus.py`), over seeds 1..200 and 50001..50200 (400 seeds):

| Guarantee | base 1 (of 200) | base 50001 (of 200) | total (of 400) |
|---|---:|---:|---:|
| slow requests >= 2 | 200 | 200 | 400 |
| a slow request's read with a queued report unsent at its READ | 200 | 200 | 400 |
| a slow request's 300.5 ms read spans a token for the node and a poll for it | 200 | 200 | 400 |

## Q2 The reference of the new level 1 on the model

`bus.fly(1, plan, "reference")` passes all 16 level-1 checks on 400/400 seeds. Smallest timed or
counted margins (reference worst over 400 seeds; limit; margin):

| check | quantity | limit | worst | seed | margin |
|---|---|---:|---:|---:|---:|
| `token` | first byte after a token, us | 15000 | 16 | 1 | 99.89 % |
| `poll-answer` | first byte after a token or poll, us | 15000 | 16 | 1 | 99.89 % |
| `reply` / `postponed` | reply or Reply Postponed, us | 250000 | 16 | 1 | 99.99 % |
| `outbox` | tokens a report waited (counted) | 6 | 4 | 7 | 33.33 % |
| `deferred` | tokens ready data waited (counted) | 3 | 2 | 1 | 33.33 % |

The `deferred` limit is derived, not copied: the reference's worst is 2 tokens of yours between
its READ + 15 ms and the deferred answer; the least integer limit with at least 25 % margin is
`ceil(2 / 0.75) = 3` (`V_DEFERRED_TOKENS1 = 3`), margin (3-2)/3 = 33.3 %. Level 2's limit stays 4.
Smallest margin of every timed or counted check is 33.33 % (outbox and deferred), above 25 %.

## Q3 Wrong firmwares for the new level 1

All rows are model options in `MUTANTS1`; each fails at seeds 1 and 2 and on 400/400 seeds.
`s1`/`s2` are the checks failing at seeds 1 and 2; `caught` is the share failing at least one
check; `old five` is the share caught by the existing checks `token`, `poll-answer`, `turn`,
`one-frame`, `outbox`; `old all` adds `frame-check`, `reply`, `ignores`, `frame-gap`.

| row (what the student wrote) | model option | s1 failed | s2 failed | caught | old five | old all |
|---|---|---|---:|---:|---:|---:|
| (a) bus thread does the slow read itself | `slow_in_bus_thread` | deferred,ignores,one-frame,poll-answer,postponed,turn | deferred,poll-answer,postponed,turn | 400/400 | 400/400 | 400/400 |
| (b) answer 300 ms late, plain reply, no Reply Postponed | `slow_without_postponed` | deferred,postponed,turn | deferred,postponed,turn | 400/400 | 400/400 | 400/400 |
| (c) Reply Postponed sent, data never follows | `deferred_never` | deferred | deferred | 400/400 | 0/400 | 0/400 |
| (d) data follows without a token | `deferred_without_token` | deferred,turn | deferred | 400/400 | 91/400 | 124/400 |
| (e) value read before the request (stale) | `stale_value` | deferred,frame-gap,reply | deferred,frame-gap,reply | 400/400 | 0/400 | 400/400 |
| (f) two slow requests at once, second lost | `one_deferred_slot` | deferred | deferred | 400/400 | 0/400 | 0/400 |
| (f) two slow requests at once, second answered with the first's value | `deferred_reuses_first` | deferred | deferred | 400/400 | 0/400 | 0/400 |
| (g) two data frames in one token (generic) | `two_frames` | one-frame | one-frame | 400/400 | 400/400 | 400/400 |
| (g) deferred data and a queued report in one token | `deferred_plus_report` | one-frame | one-frame | 400/400 | 400/400 | 400/400 |

No row is catchable only by the host suite: `host-tests` never compiles `turnkeeper.c`, and every
row above fails a run check (`postponed`, `deferred`, `turn` or `one-frame`) at both seeds.
`stale_value` is caught by `reply` (an old level-1 check outside the five listed); `deferred_never`,
`one_deferred_slot` and `deferred_reuses_first` are caught only by `deferred`; the pair rows need
the pair guarantee of Q1 (distinct points guarantee `deferred_reuses_first` cannot pass by chance).
The existing checks `token`, `poll-answer`, `turn`, `one-frame`, `outbox` already catch (a), (b),
(g), and `turn` on 91/400 seeds of (d) (with `ignores` too, 124/400 old all); they miss (c),
(e)'s five, (f) and the rest of (d).

## Q4 Accepted alternatives of the new level 1

All pass every check on 200 + 200 seeds (400/400); the model has no processor-cost model, so the
cost estimate is **not estimated** (`BUDGET`/`SPIN_SECONDS` only truncate `never_sleeps`).

| alternative | design | base 1 | base 50001 | total |
|---|---|---:|---:|---:|
| `single_reader` | one reader thread, queue of 4, reads one after another | 200/200 | 200/200 | 400/400 |
| `reader_per_request` | a reader per request, both pair reads at once | 200/200 | 200/200 | 400/400 |
| `postpones_all` | every request postponed, data with a token | 200/200 | 200/200 | 400/400 |
| `poller_1ms` | bytes taken by a 1 ms poll | 200/200 | 200/200 | 400/400 |
| `waits_10ms` | acts 10 ms after a frame | 200/200 | 200/200 | 400/400 |
| `drop_25ms`, `drop_90ms` | cut frame dropped after 25 or 90 ms | 200/200 | 200/200 | 400/400 |

## Q5 Size

Typed lines are non-blank lines new or rewritten from the level's own starter
(`pace.typed_lines_by_file`). Measured current trees: level 1 = 155 (tk_frame 86, turnkeeper 69),
level 2 = 184 (tk_frame 5, turnkeeper 179).

Lines that move from `reference/firmware-l2/src/turnkeeper.c` into level 1:
- lines 31-34: `struct asked` and the two `K_MSGQ_DEFINE` queues (3 non-blank lines);
- lines 58-75: `reader()` and the two `K_THREAD_DEFINE` calls (15 non-blank lines);
- lines 77-85: `send_queued` with a deferred answer first (2 rewritten lines: comment and if);
- lines 226-232: the slow branch of `request` (6 non-blank lines).
Total: 3 + 15 + 2 + 6 = 26 typed lines moved to level 1, and 3 + 15 + 8 + 6 = 32 typed lines
that level 2 no longer adds.

Arithmetic: new level 1 = 155 + 26 = **181** typed lines (60..250); new level 2 = 184 - 32 =
**152** typed lines (60..250). The exact measurement is a bn08 gate item; both are inside 60..250
with no choice needed. (Reference raw files: new level 1 would be 114 + 117 = 231 lines; level 2
reference stays 127 + 287 = 414.)

## Q6 Level 2 after the move

- Check list: 22 checks (level 1's 16, now including `postponed` and `deferred`, plus R10-R13
  and R16: `lost-token`, `retry`, `search`, `new-master`, `poll-rate`, `sole`). Level 2's points
  stay 55; level 1 becomes 38 (32 + 6 for `postponed`, `deferred` at weight 3). In `table.py`
  `postponed` and `deferred` change from level 2 to level 1 once bn08 edits the grader table and
  statements; level 2 still judges them because rows of level 1 count at level 2.
- Plan: slow requests **stay** in level 2's plan unchanged, as a regression of level 1: level 2's
  statement says every level 1 requirement still counts, and the slow answers still interact with
  level 2's faults (lost token, search, sole). Keeping the plan also makes the old-plan comparison
  exact.
- EXPECTED rows: `deferred_never`, `deferred_without_token`, `one_deferred_slot`,
  `slow_without_postponed` move to `[level 1]`; the other 16 wrong rows, 11 alternatives, the two
  tolerated rows and the five red-team/graded rows stay in `[level 2]`; new rows at level 2: none
  (`slow_in_bus_thread`, `deferred_reuses_first`, `deferred_plus_report` are new level 1 rows).
- Margins: `docs/margins.json` unchanged (no flight in bn07). On its 20 level-2 seeds the model's
  12 measured worsts are identical at 6e0d9d3b and now (`q6_old`: 12 equal, 0 diff). Compared with
  the file's twin numbers, 15 rows differ and 6 are equal (all in `docs/bn07-study-rows.tsv` section
  q6; e.g. level 2 `token` file 58 us vs model 16 us, `outbox` 4 = 4, `deferred` 2 = 2,
  `poll-rate` 50/50 and `new-master` 195 equal; the file's `retry` 25530/26009 vs model
  25992/25992, `lost-token` -475/+1 vs -16/-16, `sole` 2873182/37954 vs 2872389/36617). Level 1's
  4 file rows differ because the plan changed (token 19->16, poll 19->16, reply 20->16,
  outbox 2->4).

## Q7 Draft statement sentences (level 1) and three hints

Every number below is produced by a function/constant of `bus.py` named in parentheses.

```
R14 | A request for a slow point (0x80..0xFF; bus.py draw slow range 0x80..0xEF, Node.request
point >= 0x80) is answered with Reply Postponed (type 7, no data) within 250 ms
(bus.REPLY_LIMIT = 250000 us) | 250 ms | MS/TP's reply delay | postponed
R15 | Its data then goes with a token, when it is ready (a slow read takes 300.5 ms;
bus.SLOW_READ = 300497 us), with a value read after the request; two slow requests can be
waiting at once | at most 3 tokens of yours pass while it is ready (bus.V_DEFERRED_TOKENS1 = 3) |
this lab's count | deferred
Reading order: ..., reply (R6), postponed (R14), deferred (R15), outbox (R7), one-frame (R4),
frame-gap (R9).
D2: A broadcast request goes to address 255 (bus.py draw: build(DER, 255, ...)); it draws nothing.
R7: A queued report is sent once, with a token, and before the token is passed.
R9: An unfinished frame is dropped after a silence threshold between 20 and 90 ms
(bus.Rx drop_us default 60000 us; gaps 2..12 ms kept bus.KEEP_GAP, 130..200 ms dropped
bus.DROP_GAP); any threshold in that range is accepted.
```
Line count of the statement block above: 13 lines (limit 25).

Three new hints for `docs/hints-l1.md` (gentle to specific, each naming a check):
1. (`postponed`) A slow point takes about 300 ms (`bus.SLOW_READ/1000`); answer the request at
   once with Reply Postponed (type 7) and let another thread do `tk_point_read`.
2. (`deferred`) Keep ready slow answers in a queue; with the token send one deferred answer
   before a queued report, and only while holding the token; two requests can be waiting at once.
3. (`one-frame`) One data frame a token: if a deferred answer and a queued report are both ready,
   send the deferred answer this turn and the report on a later token.

## Q8 What bn08 must build and fly

Numbered build and flight list (counts):
1. Build **2 images** (`lab build` twice): `turnkeeper:bn08-l1` and `turnkeeper:bn08-l2` from the
   bn08 commit.
2. Edit the participant/grader surface: `ide/problem/problem.md` (R14/R15, Q7 draft, reading
   order, D2 fixes); `docs/hints-l1.md` (3 hints); `levels/2/problem/problem.md` (R14/R15 now
   level 1, slow handling already in starter); `reference/firmware-l1/src/turnkeeper.c` (+26
   typed lines); `levels/2/firmware/src/turnkeeper.c` = new level 1 solution; `trusted/tools/table.py`
   (`postponed`/`deferred` level 1), `scenario.yaml` (`checks_level1` + two, estimated minutes),
   `docs/SCENARIO.md`, `docs/INSTRUCTOR.md`, `trusted/mutations/EXPECTED` and patches/alternatives
   (for Q3/Q4 rows; move the 4 rows to l1), `trusted/tools/grade.py` budget level 2 = 100 s
   (>= 3 x 32.1 s), level 1 provisional 40 s marked "to be measured in bn08", `docs/MEASUREMENTS.md`.
3. Fly **4 pods** (`lab batch` / `lab run`): pod 1 level 1 matrix pack (reference, starter, 20 old
   + 7 new/moved wrong rows, 7 accepted alternatives, red-team rows at seeds 1, 2, graded rows;
   includes the equal reference pair for gate (m)); pod 2 level 2 matrix pack (16 wrong, 11
   alternatives, 2 tolerated, red-team; seeds 1, 2); pod 3 level 1 reference margins (the
   margins.json seed set, 20 seeds); pod 4 level 2 reference margins (20 seeds). Add 2 single
   graded runs if starter/reference are not rows of the matrix packs: **6 pods** at most. Total:
   2 builds + 4-6 pods.
4. Re-run `pytest trusted/model tests` and update `docs/margins.json` from bn08 flights; judge the
   moved rows with `labkit.matrix compare --level 1 --level 2`; record the measured budget result
   for level 1.
Risks (FAIL-HARD): the likely novice miss is doing the slow `tk_point_read` in the bus thread or
answering the slow request only when the read returns: a 300.5 ms block misses the 250 ms
`postponed`, 15 ms `token`/`poll-answer` and `turn` deadlines; hint 1 (and the Q7 R14 sentence)
answers it by saying Reply Postponed at once and another thread for the read. The second miss is
sending the deferred answer without the token or with the queued report in the same turn; hints 2
and 3 answer those; a queue of one loses the second of the pair (Q3(f)), hint 2's "two requests
can be waiting at once" answers it.

## Predicted and found

- Q1: predicted 3 slow requests and all three guarantees on 400/400; found 400/400 on each
  guarantee (and the draw is deterministic over the two bases).
- Q2: predicted deferred worst 1 or 2 and limit 2/3, outbox worst 2..3 of 6; found deferred worst
  2 with limit 3 (33.33 %), outbox worst 4 of 6 (33.33 %), still above 25 %.
- Q3: predicted `slow_in_bus_thread` fails token/poll-answer/ignores/reply too; found at seeds
  1-2 `deferred,ignores,one-frame,poll-answer,postponed,turn` (seed 1) and
  `deferred,poll-answer,postponed,turn` (seed 2), all 400 caught; `slow_without_postponed` did
  not fail ignores/one-frame at seeds 1-2 (deferred,postponed,turn all 400); `deferred_without_token`
  fails turn on 91/400 and turn/ignores on 124/400 (not ~40 %); `stale_value` is caught by old
  `reply` but not by the listed old five; `deferred_plus_report` was added and fails one-frame
  400/400.
- Q4: predicted the three new alternatives and all four old level-1 alternatives pass 400/400;
  found all seven 400/400.
- Q5: predicted 193 and 151; the line-range arithmetic gives 181 and 152 (both inside 60..250).
- Q6: predicted level 2 plan unchanged, four rows moved, no new level 2 rows, reference-l2
  margins unchanged; found model level 2 margins identical at 6e0d9d3b and now on 12 of 12
  measures (20 seeds), and the docs/margins.json file-vs-model differences listed in the study
  (15 diff, 6 equal; level 1 differs because its plan changed).

## Not done

- No pod, build, image or firmware flight (bn07 is design only; bn08 follows).
- `ide/`, `levels/`, `firmware/`, `reference/`, `docker/`, `trusted/renode/`, `trusted/native/`,
  `trusted/mutations/`, `scenario.yaml`, `trusted/tools/table.py` and `grade.py` are untouched
  (D5); the statement/table/EXPECTED/C-patch changes and budget edits are listed for bn08 in Q8.
- Processor cost of the new level 1 and its budget are "to be measured in bn08"; the model has no
  processor-seconds model, so Q4 says "not estimated".
- `tests/test_mutations.py` carries the bn07 model-only rows explicitly (new rows have no C patch
  yet; moved rows' patches are still under `l2/` until bn08).