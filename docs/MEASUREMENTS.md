# PinVault: measurements

Level 1, on the lab cluster, 25 December 2026. Nothing here is graded; it says why the limits of a run are what they are.

| What | Value | From |
|---|---|---|
| Virtual time of a run | 232 to 235 s | `pv04-first`, seeds 1001 and 1002 |
| Renode, processor time | 44.1 and 44.3 s | the same, one processor |
| Renode, wall time | 44.4 s | the same |
| Whole graded run with build | 78 and 79 s | the same, 1 CPU |
| Starter, stopped by the host suite | 33 s | the same |
| Peak memory of the pod | 940 MB | the same; `--cpu 1 --mem 1536Mi` is enough for a run that does not reset without end. The reset macro loads the ELF and fills the RAM, and Renode keeps about 0.2 MiB each time: `reset_loop` came to 1.9 GiB, so a matrix flies at 2560 MiB (`pv13mx` lost two pods of level 2 at 1536) |
| Slowest answer of the reference | 0.028 ms (limit 100 ms) | the same |
| Largest leak of the reference | 0 instructions (limit 0.5) | the same, 36 cycles in each of two runs |
| Compare of six digits, constant time | 72 instructions for each of 200 entries | spike `pv01-spike2` |
| The same with an early exit | 27 instructions, 8 more for each right digit | spike `pv01-spike2` |
| Step of Renode's virtual time | 125 ns, eight instructions | spike `pv01-spike2` |

`CPU_BUDGET_S` in [grade.py](../trusted/tools/grade.py) was 300 s of processor time on that image (now 180 and 380 s; see the table below) and `WALL_LIMIT_S` 700 s. Before labkit 1.9.0 a firmware that was over the budget failed `run-completes` and was not void.

Virtual time is not held to real time (`SetGlobalAdvanceImmediately`), so the 230 s take 44.

The twin in Python writes the same `front.log` as the C# front: 1730 lines for seed 1001 are equal except for the time the firmware
takes to compute ([test_twin.py](../tests/test_twin.py)).

## Level 2

`pv06-l2-first` ran the earlier level 2 (journal alone): reference, `slow` and `two_records` passed on seeds 11 and 12, the starter failed what the
twin had said, and all eight logs had the events of the twin in the same order. Reference: 417 s simulated, 80 s of processor time, 117 s a row.

| Merged level | Value | From |
|---|---|---|
| Virtual time of a run | 575 s | `pv08-l2-first`, seed 11 |
| Renode, processor time | 111 s, 2.7 times below `CPU_BUDGET_S` | `pv07-l2-first`, seed 11 |
| Whole graded run with build | 139 to 158 s | `pv08-l2-first`, 1 CPU, five runs |
| Peak memory of the pod | 851 MB | the same |
| Slowest answer | 0.04 ms reference, 0.99 ms `two_records`, 23.8 ms `slow` | `pv07-l2-first` |
| Two runs of one seed | `front.log` the same byte for byte | `pv08-l2-first` |

`pv07-l2-first` was void: the plan had entries between two ticks of the front, which the twin does not have. Its logs were right, and judged
with a tolerance of one tick they pass every check. `pv08-l2` has the
plan on ticks: reference (seed 11 twice, 12), `slow` and `two_records` pass, the starter gets its baseline.

## The host suite of pv11 (30 December 2026)

`pv10-l2` failed correct journals. Its cases `cut-9` and `cut-10` took for granted that an append is over after eight store operations. A journal that copies
all 16 PINs when the page changes needs 65, so the cut hits that append and the state from before it is right. Its PINs could
hold the nibbles A to F, which no keypad types, so a journal that stores a PIN as a number failed too. In the persona round on `pv10-l2` five of six
sessions met one of the two: of 24 runs that a red host suite ended, 21 had a journal that passes every case now.

What the suite does since: the driver says after each append whether the power was still on, and the expected state follows from that; PINs are six
digits; the cuts go up to the 70th operation; a failure says what was expected. [accepted/l2/copy_all](../accepted/l2/copy_all) has both designs and is a row of the
matrix. The reference copies only changed PINs, which is why no row had shown it.

On the images `pv11-l1` and `pv11-l2` (commit `58aae2f4`) the whole matrix was flown again: 97 rows at level 1 and 82 at level 2, two or more seeds a design,
none void. All 40 wrong firmwares of level 1 and 33 of level 2 fail a check of the run, the 2 and 3 accepted designs pass, `copy_all` among them, and
no row differs from `EXPECTED`. The reference's `front.log` of one seed is the same byte for byte in two runs at each level. The margins (`margins.json`) did not move.

## The images pv12 (30 December 2026)

Two checks of level 2 were repaired in `5912e9a8`: `constant-time` and `slot-hiding` no longer drop a cycle for a write into another page (only an erase
disturbs one), and `wear` counts each page from its first erase to its last. On `pv12-l1` and `pv12-l2` the whole matrix flew again: 99 rows at level 1
and 95 at level 2, none void, no row differs from `EXPECTED`. 40 and 33 wrong firmwares fail a check of the run, the 4 and 6 attacks fail, the 2 and 5
accepted designs pass, `mirrored` and `page_of_15` among them. The reference's `front.log` of one seed is the same byte for byte in two runs at each
level. Of the margins only `wear` moved: 32.0 entries for each erase instead of 29.8 against the 15 that are asked for, because the parts of a page at both
ends of the phase no longer count.

## PinVault on labkit 1.9.0 (31 December 2026)

Images `pv13-k19d-l1` (sha256:d00c969f...) and `pv13-k19d-l2` (sha256:0858c3c5...); one pod a level, `--cpu 1 --mem 1536Mi`.
Shares are the highest in the run (the last mark's share since the start); the reference over seeds 11 to 14, the others seed 11. Processor and wall seconds are Renode's.

| Run | Level | Share | Limit | Processor s | Renode wall s | Graded row s |
|---|---:|---:|---:|---:|---:|---:|
| reference, seeds 11 to 14 | 1 | 0.0041 to 0.0045 % | 60 % | 45.8 to 50.2 | 46.6 to 50.7 | 81 to 88 |
| accepted `slow` (sleeps 10 ms, polls with `k_busy_wait(20 ms)` before the answer) | 1 | 1.29 % | 60 % | 52.4 | 52.9 | 91 |
| `spin` | 1 | 92.9 % | 60 % | 62.7 | 65.2 | 99 |
| `poll_yield` | 1 | 92.9 % (stopped at the 3 % mark) | 60 % | 167.0 | 172.8 | 207 |
| `reset_loop` | 1 | no mark | 60 % | 180.1 | 187.3 | 224 |
| reference, seeds 11 to 14 | 2 | 0.0037 to 0.0041 % | 60 % | 97.4 to 109.6 | 98.2 to 110.9 | 138 to 152 |
| accepted `slow` | 2 | 1.01 % | 60 % | 117.6 | 119.5 | 161 |
| `spin` | 2 | 97.1 % | 60 % | 152.7 | 169.8 | 209 |
| `poll_yield` | 2 | no mark | 60 % | 380.1 | 410.7 | 452 |

Lost count at a reset, measured in `pv13-probe2` (same firmware and model with an extra instruction count in the front's log, level 2, seed 11): by the 90 % mark the reference had executed 5,464,552 instructions, the kit recovered 1,210,391 (lost 4,254,161, 77.8 %); `slow` recovered 332,936,790 of 954,570,405 (lost 65.1 %), 1.01 % marked against 2.88 % actual. The marked share is always at or below the actual one, so the undercount is on the safe side. `front.log` and `uart.log` are byte-identical to `pv12` for seeds 11 to 14 at both levels (seed 14 of `pv12` flown from `pv12-l1`/`pv12-l2` as `pv13-old-l1`/`pv13-old-l2`), with no RESULT line differing.

## The images pv13 (1 January 2027)

`pv13-l1` and `pv13-l2` (commit `495c78b6`, labkit 1.10.0) flew the whole matrix: 109 rows at level 1 (`pv13mx`) and 105 at
level 2 (first rows in `pv13mx`, the rest in `pv13b`), none void, no row differs from `EXPECTED`. 44 and 37 wrong firmwares
fail a check of the run, the 4 and 6 attacks fail, the 2 and 5 accepted designs pass. The reference's `front.log` of one seed is
the same byte for byte in two runs at each level, and no margin moved.

- Reference: 78 to 81 s a graded row at level 1, 137 to 147 s at level 2, 801 to 907 MiB.
- `reset_loop_late` ends in two ways. At level 1 the next part begins 2.8 s after the loop, with an empty store, and ends
  it: 126 s, `answers` and `constant-time` fail. The prediction had said `run-completes` and was corrected. At level 2
  the loop lasts until the processor budget: 424 s, `run-completes`.
- Peak of a loop of resets: 1,430 MiB at level 1 and 1,929 MiB at level 2. The first flight of level 2 at 1,536 MiB lost both its pods there.
