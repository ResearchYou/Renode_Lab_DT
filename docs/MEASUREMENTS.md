# PinVault: measurements

Level 1, on the lab cluster, 25 December 2026. Nothing here is graded; it says why the limits of a run are what they are.

| What | Value | From |
|---|---|---|
| Virtual time of a run | 232 to 235 s | `pv04-first`, seeds 1001 and 1002 |
| Renode, processor time | 44.1 and 44.3 s | the same, one processor |
| Renode, wall time | 44.4 s | the same |
| Whole graded run with build | 78 and 79 s | the same, 1 CPU |
| Starter, stopped by the host suite | 33 s | the same |
| Peak memory of the pod | 940 MB | the same; `--cpu 1 --mem 1536Mi` is enough |
| Slowest answer of the reference | 0.028 ms (limit 100 ms) | the same |
| Largest leak of the reference | 0 instructions (limit 0.5) | the same, 36 cycles in each of two runs |
| Compare of six digits, constant time | 72 instructions for each of 200 entries | spike `pv01-spike2` |
| The same with an early exit | 27 instructions, 8 more for each right digit | spike `pv01-spike2` |
| Step of Renode's virtual time | 125 ns, eight instructions | spike `pv01-spike2` |

`CPU_BUDGET_S` in [grade.py](../trusted/tools/grade.py) is 300 s of processor time, 6.8 times the reference, and `WALL_LIMIT_S` 700 s. A firmware
that is over the budget fails `run-completes` and is not void.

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
