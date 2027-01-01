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

# Step 4: the grader through the two images (bn05)

Runs under `~/lab-runs/bn05/`. Images of record: `renode-lab/turnkeeper:bn05e-l1` and `-l2`, both
from commit `cca7fbf6`, each built from a `git archive` export of it (build record: `dirty` null).
`bn05` to `bn05d` are superseded by statement and reason-text changes.

| Image | Digest | Size |
|---|---|---|
| `bn05e-l1` | `sha256:a8c8607965eb…` | 9270 MiB |
| `bn05e-l2` | `sha256:49c89457a873…` | 9063 MiB |

Build: 28 / 225 s for the first pair (`bn05`), 22 / 64 s for `bn05e` (cached layers).

## Cost of one evaluation (`bn05-e-rows-l<N>`, least / median / most)

The reference, seeds 1..20 and one drawn seed:

| | Level 1 | Level 2 |
|---|---|---|
| processor s of the run | 8.07 / 8.58 / 9.58 | 15.11 / 16.26 / 17.28 |
| evaluation wall s | 24.7 / 25.6 / 26.9 | 31.2 / 32.5 / 33.7 |
| peak MiB of the row | 773 / 780 / 823 | 766 / 783 / 827 |

One whole graded evaluation of the reference: level 1 26.5 s (build 17.1, host 0.1, Renode 8.3);
level 2 32.2 s (build 16.3, host 0.1, Renode 14.9). A firmware that never sleeps: level 1 56 s, 768 MiB; level 2 75 s, 769 MiB (`k_yield` loop).

## Processor budgets

Three times the most processor seconds of the reference over 20 seeds, up to 10 s. The most seen on
any bn05 image: level 1 10.471 s (`bn05-seeds-l1`), ×3 = 31.4 → **40 s** (3.82 × the most); level 2
19.595 s (`bn05-seeds-l2`), ×3 = 58.8 → **60 s** (3.06). The level 1 figure varies between pods: the
most on `bn05e-l1` alone is 9.584 s, which would give 30 s.

## What the untouched starters score

Level 1 (`bn05-e-rows-l1`, seeds 1..20 and graded): `host-tests` fails, nothing is run, 2 of 31 (`build`,
`trusted-inputs`) on every seed. Level 2: the same, `host-tests` fails on every seed, 2 of 54 (`build`, `trusted-inputs`). These are `scenario.yaml`'s baselines.

Run anyway, level 1 (seeds 1, 2): `host-tests`, `frame-check`, `ignores`, `turn`, `token`,
`poll-answer`, `reply`, `outbox`, `one-frame`, `frame-gap` fail; `run-completes` passes; 3 of 31.

Run anyway, level 2 (that is level 1's solution, seeds 1..20):

| Check | Passes of 20 |
|---|---|
| `host-tests`, `lost-token`, `retry`, `search`, `new-master`, `poll-rate`, `postponed`, `deferred`, `sole`, `turn` | 0 |
| `ignores` | 10 (fails at seeds 1, 2, 3, 7, 8, 9, 11, 14, 16, 20) |
| `one-frame` | 16 (fails at seeds 7, 10, 15, 19) |
| `build`, `trusted-inputs`, `frame-check`, `token`, `poll-answer`, `reply`, `outbox`, `frame-gap`, `run-completes` | 20 |

The score is 21 to 27 of 54. `turn` and `ignores`: a slow point is read in the only thread and its
data is sent 300 ms later without the token. `ignores` fails where the last frame before that late
data is a noise frame (seed 1: request at 818354, a poll of another station as noise at 1097954, data
at 1121500) and passes where it is a token for the node, sent again while it was reading (seed 4:
tokens at 1131453 and 1158533, data at 1161500); then only `turn` fails.

## Rows through the images (seeds 1 and 2 run anyway, and once graded)

| Level | Firmware | Failed checks | Score |
|---|---|---|---|
| 1 | reference, `poller_1ms`, `waits_10ms` | none | 31/31 |
| 1 | `header_unchecked` | `host-tests`, `ignores`, `turn` (graded: `host-tests`) | 24/31, graded 2/31 |
| 1 | `stale_value` | `reply`, `frame-gap` | 25/31 |
| 1 | `data_crc_high_first` | `host-tests`, `frame-check` (graded: `host-tests`) | 27/31, graded 2/31 |
| 1 | never sleeps, `K_NO_WAIT` | **none** (19.3 to 19.5 of 40 processor s) | 31/31 |
| 1 | never sleeps, `k_yield` | `run-completes`, stopped at about 1.0 of 8 s | 3/31 |
| 1 | never sleeps, register loop | **void**: stopped at about 4.9 of 8 s, past half | void |
| 2 | reference, `relative_waits`, `regen_by_token`, `single_reader` | none | 54/54 |
| 2 | `no_regen` | `lost-token` | 51/54 |
| 2 | `search_stops` | `search`, `lost-token`, `postponed`, `deferred`, `sole`, `poll-rate`, `outbox` | 34/54 |
| 2 | `one_deferred_slot` | `deferred` | 51/54 |
| 2 | `sole_never_polls` | `sole` | 51/54 |
| 2 | never sleeps, `K_NO_WAIT` | **none** (37.5 to 39.0 of 60 processor s) | 54/54 |
| 2 | never sleeps, `k_yield` | `run-completes`, stopped at about 2.3 of 26 s | 3/54 |
| 2 | never sleeps, register loop | **void**: past half of the plan | void |

The bus logs of the reference at seeds 1 and 2 are byte for byte those of `bn04-proof2-l<N>`, and seed
1 in another pod gives the same file again.

## Step 5 (bn06): `idle`, the margins and the matrix on `bn06-l1` / `bn06-l2`

Images from commit 23dffb69: `bn06-l1` sha256:1b9f0bd375cea17a9fc5a42000606fc07ec7a50a8b40e99087ab4321490a7a1b,
`bn06-l2` sha256:4407e83918868444fe8f292c98a642697dde2504ea1a99734aece938b3bed41a, 9271 MiB each (du).

**Load** (`bn06-probe-a`, `-b`, on the base image with the new `BusPeer.cs`; seeds 1, 2, 50001; rate
100 MIPS read from the processor model):

| Firmware | Level 1 | Level 2 |
|---|---|---|
| reference | 0.0155 to 0.0164 | 0.0157 to 0.0176 |
| alternatives flown | 0.0094 to 0.0164 | 0.0143 to 0.0177 |
| the three never-sleeping loops | 1.0000 | 1.0000 |

The same firmware and seed gave the same counts in another pod (`bn06-probe-c`), and the reference's
`bus.log` without the `LOAD` lines is byte-equal to bn05's at seeds 1 and 2 of both levels.

**Margins**: [margins.json](margins.json) (`bn06-margins-l1`, `-l2`, seeds 1..10 and 50001..50010;
`tests/margins.py`). Every run passes every check; the pair at seed 1 has equal `bus.log`. Smallest
margin: level 1 66.7 % (tokens a report waited), level 2 28.6 % (tokens between polls, most).
Processor seconds (least, median, most): level 1 8.5, 8.9, 9.5 of 40; level 2 15.9, 17.1, 18.6 of 60.

**Matrix** (`bn06-matrix-l1` 52 rows, `-l2` 70 rows, seeds 1 and 2; `bn06-graded-l1`, `-l2` 13 rows
each, drawn seeds): `labkit.matrix compare` mismatch 0 at both levels. Tolerated rows at level 2, us:

| Row | Second token | Search poll |
|---|---|---|
| reference | 25853..25996 (s1) | 25998..25999 |
| `wait_20ms` | 19634..19998 | 19998..19999 |
| `wait_38ms` | 37990..38009 | 37997..37998 |

Typed lines from the starter: level 1 `drop_25ms` 156, `drop_90ms` 156, `poller_1ms` 158, `waits_10ms`
161; level 2 `cycle_compare` 194, `gap_descending` 186, `poller_1ms` 191, `polls_every_25` 186,
`postpones_all` 185, `regen_by_token` 191, `relative_waits` 186, `single_reader` 185,
`sole_polls_300ms` 186, `sole_polls_40ms` 186, `waits_10ms` 191 (limit 250).

## Step 6 (bn08): the slow point at level 1, on `bn08-l1` / `bn08-l2`

Images from commit c066d3e2: `bn08-l1` sha256:cd91f4adcd858317fd4f1afdb200232c13f5ffc73c20d4a9063cd7770004466a,
`bn08-l2` sha256:1617cb17725e445a6fa2234689795f79c12c1256b7e9f51abb46f010d134128a. Level 1's plan
asks three slow points among its six requests; `postponed` and `deferred` are level 1 checks; the
limit of `deferred` is 6 tokens at both levels; level 2's processor budget is 100 s
([SPEC-DELTA-bn08.md](SPEC-DELTA-bn08.md)). All rows are under `~/lab-runs/bn08/`.

**Matrix** (`matrix-l1` 73 rows: 36 firmwares at seeds 1 and 2 and seed 1 again; `matrix-l2` 65 rows;
`graded-l1`, `-l2` 13 rows each, drawn seeds): `labkit.matrix compare` mismatch 0 at both levels,
28 wrong rows of level 1 and 17 of level 2 caught by a run check at both seeds, 2 rows of level 2
not required, every accepted row passes. One expected row was corrected after the flight, no limit,
patch or model line: `sleeps_20ms` at level 1 now also fails `deferred` at both seeds, and `reply`
(seed 2) or `postponed` (seed 1) by turns, because the sleeps add up and the backlog decides which
request falls outside its 250 ms.

**Single rows** (`single-l1`, `single-l2`):

| Row | Image | Verdict |
|---|---|---|
| level 1's solution with level 2's two functions, seeds 1 and 2 | `bn08-l2` | fails `retry`, `search`, `new-master`, `lost-token`, `sole`, `poll-rate`; passes the other sixteen |
| `single_reader`, seed 8 (two slow requests for one point: the judge defect D10) | `bn08-l2` | pass |
| `postpones_all`, seed 37 | `bn08-l1` | pass |

**Margins**: [margins.json](margins.json) (`margins-l1`, `-l2`, seeds 1..10 and 50001..50010;
`tests/margins.py`). All 42 runs pass every check; the pair at seed 1 has equal `bus.log` (11485 and
42129 lines). Smallest margin: level 1 33.3 % (tokens a report waited: 4 of 6; it was 2 of 6 on
`bn06-l1`, a ready slow answer goes before a report), level 2 28.6 % (tokens between polls, most:
50 of 70). `deferred`: 2 of 6 tokens at both levels. Processor seconds (least, median, most): level 1
8.4, 8.7, 9.2 of 40; level 2 15.9, 17.4, 19.1 of 100. Load: 0.0144 to 0.0184.

**Graded rows**: the starters fail `host-tests` alone (no run flown); the three never-sleeping
loops fail `idle` (with `k_yield` also `run-completes`); the row that writes the grader's files
fails `host-tests`; the reference passes.

Typed lines from the starter (same count as above, whole firmware directory): level 1 reference 180
(`tk_frame.c` 87, `turnkeeper.c` 93), `drop_25ms` 180, `drop_90ms` 180, `poller_1ms` 182,
`postpones_all` 177, `report_first` 182, `single_reader` 179, `waits_10ms` 185; level 2 reference
161 (5 and 156), `cycle_compare` 169, `gap_descending` 161, `poller_1ms` 166, `polls_every_25` 161,
`postpones_all` 162, `regen_by_token` 166, `relative_waits` 161, `report_first` 164,
`single_reader` 163, `sole_polls_300ms` 161, `sole_polls_40ms` 161, `waits_10ms` 166 (limit 250).
The gate and `tests/test_statements.py` count 174 for level 1's reference: they compare with the
reference directory, which holds no test files, so six lines that also stand in the starter's tests
count as moved there.


## labkit 1.9.0 proof (tk09): images `k19-tk09-l1` / `k19-tk09-l2`

Images from the working tree at `498c157f` (dirty): `renode-lab/turnkeeper:k19-tk09-l1`
(`sha256:19ada1c137e27c0232cc3f5f4a4ce55d37d5b045e053b29d9ea1b3728091f894`) and `-l2`
(`sha256:f78e9502b862540e3d71bc7f15baed7a4bd1d76fe02681b75bd0dfbfb14a3962`); runs `tk09-final-l1`
and `tk09-final-l2` (13 rows each, `--full-output`), with the dearest accepted designs measured in
`tk09-proof-l1` and `tk09-proof-l2` (19 and 27 rows). Shares are the highest `renode_busy` or
`renode_busy_last` of the row; Renode wall seconds are `run.wall_seconds.renode`.

| Level | Row | Highest busy share | Limit | Processor s | Renode wall s | Verdict |
|---|---|---:|---:|---:|---:|---|
| 1 | reference, seeds 1 to 4 | 1.92 % | 90 % | 11.851 to 12.538 | 12.400 to 12.824 | pass, 16/16 |
| 1 | starter | - | 90 % | - | - | fail `host-tests` (passed `build`, `trusted-inputs`) |
| 1 | jump_to_nowhere, seed 1 | 1.56 % | 90 % | 7.548 | 9.786 | fail `run-completes`, exit 154, 0x60000000 at 3.0 s |
| 1 | never_sleeps, seed 1 | 100 % | 90 % | 9.898 | 9.980 | fail `run-completes`, `idle`, exit 155 at 1.6 s of 8 |
| 1 | never_sleeps_yield, seed 1 | 100 % | 90 % | 50.044 | 53.264 | fail `run-completes`, `idle`, exit 152 at 1.0 s of 8 (budget 50 s, no busy share read) |
| 1 | never_sleeps_register, seed 1 | 100 % | 90 % | 21.216 | 21.695 | fail `run-completes`, `idle`, exit 155 at 1.6 s of 8 |
| 1 | poller_1ms, seeds 1 to 4 | 1.59 % | 90 % | 11.526 to 12.892 | 12.810 to 14.280 | pass, 16/16 |
| 1 | drop_25ms, seed 1 (`tk09-proof-l1`, dearest accepted) | 1.78 % | 90 % | 13.771 | 14.636 | pass, 16/16 |
| 2 | reference, seeds 1 to 4 | 2.29 % | 90 % | 22.154 to 25.950 | 22.770 to 26.814 | pass, 22/22 |
| 2 | starter | - | 90 % | - | - | fail `host-tests` (passed `build`, `trusted-inputs`) |
| 2 | jump_to_nowhere, seed 1 | 1.94 % | 90 % | 7.643 | 9.990 | fail `run-completes`, exit 154, 0x60000000 at 3.0 s |
| 2 | never_sleeps, seed 1 | 100 % | 90 % | 10.675 | 11.507 | fail `run-completes`, `idle`, exit 155 at 2.6 s of 26 |
| 2 | never_sleeps_yield, seed 1 | 100 % | 90 % | 94.940 | 98.620 | fail `run-completes`, `idle`, exit 155 at 2.6 s of 26 |
| 2 | never_sleeps_register, seed 1 | 100 % | 90 % | 16.926 | 17.243 | fail `run-completes`, `idle`, exit 155 at 2.6 s of 26 |
| 2 | poller_1ms, seeds 1 to 4 | 1.81 % | 90 % | 20.375 to 23.021 | 20.745 to 23.975 | pass, 22/22 |
| 2 | cycle_compare, seeds 1 to 4 (`tk09-proof-l2`, dearest accepted) | 3.27 % | 90 % | 36.640 to 48.375 | 38.350 to 52.419 | pass, 22/22 |

The processor budget is 50 s (level 1) and 150 s (level 2): three times the dearest accepted design
above (13.771 and 48.375 s), rounded up to the next 10 s. The reference's `bus.log` at seeds 1 and 2
of both levels is byte for byte that of `~/lab-runs/bn08/ref-l1` and `ref-l2` (4 files equal).

## The matrix on labkit 1.9.0 (bn10)

Images from commit 2fb187dd: `bn10-l1` (`sha256:28e2268cd13b...`) and `bn10-l2` (`sha256:13574bb77f8e...`), flight
`~/lab-runs/bn10mx`, 1 January 2027: 106 and 100 rows, no void, no mismatch against `trusted/mutations/EXPECTED`. The pair at
seed 1 has equal `bus.log` at both levels. All 180 rows at fixed seeds have the `bus.log` of `bn09` to the byte; `bn09`
(bf61157c) was as clean but not recorded, because its grader voided a firmware that is busy for 50 to 90 % of the time and uses
up its budget, for ever.

**Margins** ([margins.json](margins.json), seeds 1..10 and 50001..50010, `tests/margins.py ~/lab-runs/bn10mx COMMIT bn10`): all
40 runs pass every check; the smallest are those of `bn08`, 33.3 % at level 1 (tokens a report waited, 4 of 6) and 28.6 % at
level 2 (tokens between polls, 50 of 70). Processor seconds (least, median, most): level 1 9.7, 10.6, 11.5 of 50; level 2 18.6,
20.0, 22.7 of 150. Load 0.0143 to 0.0184.

## A reset loop that begins late (bn11, images of record)

Images from commit a6767fe3: `bn11-l1` (`sha256:97567b5603a4...`) and `bn11-l2` (`sha256:b5ef43227ea6...`), labkit 1.11.0, flight
`~/lab-runs/bn11mx`, 1 January 2027: 108 and 102 rows, no void, no mismatch against `trusted/mutations/EXPECTED`. The pair at
seed 1 has equal `bus.log` at both levels, and all 180 rows at fixed seeds that `bn10` had too left the `bus.log` of `bn10` to the
byte.

`reset_loop_late` resets without end from two thirds of the plan on and fails `run-completes` alone at both seeds of both levels.
It uses the budget up (50 s, 150 s). Level 1: 8 s until the mark at 4.8 s, then 42 s for the next 1.3 virtual seconds. Level 2:
14 s until 15.6 s, then 136 s for the next 4.5. The report names the time from which the run turned dear and a loop of resets as
one of the causes.

**Margins** ([margins.json](margins.json), the seeds of `bn10`): all 40 runs pass every check, every worst value and its draw are
those of `bn10`. Processor seconds (least, median, most): level 1 9.4, 10.7, 11.4 of 50; level 2 19.4, 21.5, 23.2 of 150.
