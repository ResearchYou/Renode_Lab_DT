# StackWatch: measurements on the twin (sw04, sw05, sw06, sw19)

## sw19: a reset fills all the RAM, labkit 1.8.0

Images of record since 31 December, built from commit `9b16dc9f`; runs under `~/lab-runs/sw19mx/`. Up to `sw06`
a reset filled 128 of the 256 KiB of SRAM Renode gives the machine, and state kept in the upper half survived it (`upper_ram`,
[INSTRUCTOR.md](INSTRUCTOR.md)).

| Tag | Digest |
|---|---|
| `sw19-l1` | `sha256:b73f730efe211df5e2d883246ffbf34764f7db94da1db54aac78eafc69e9d3a6` |
| `sw19-l2` | `sha256:927696b43d2082795a24a0103ce86724951ada67e836edbae0e85adb4cbd54f7` |

The whole pack (`tests/pack_rows.py --part all`), 93 and 106 rows: `labkit.matrix compare` gives `mutants=23 killed-by-run-check=23
... red-team=4 solution=11 ... mismatch=0 OK` and `mutants=28 killed-by-run-check=28 ... red-team=4 solution=11 ... mismatch=0
OK`. Seed 1 twice in one pod leaves equal `bench.log` and `store.txt` at both levels.

The reference at seeds 1..10 and 50001..50010 passes every check. Processor seconds, least / median / most: 5.9 / 6.5 / 7.4 at
level 1, 6.4 / 6.9 / 7.5 at level 2 (budget 20 s; other flights ran on the nodes). Smallest margin: level 1 62.8 % (the
processor budget), level 2 40.0 % (longest healthy job, 36 of 60 ms). The values of virtual time are those of `sw06`.

## sw06: the draw, the images and the margins

sw06 changed level 2's draw ([SPEC-DELTA-sw06.md](SPEC-DELTA-sw06.md)): **level 2's logs of sw04 and
sw05 are of another draw and are superseded.** Level 1's plans did not change. Runs under
`~/lab-runs/sw06/`.

Images, built from commit `259fafc4` (clean tree, an export of `HEAD` without the tree's credential
file):

| Tag | Digest | `du -sxm /`, MB | build, s |
|---|---|---:|---:|
| `sw06-l1` | `sha256:97320de8665a60a86e416afc147f457d8be0f7594e114c5e5a84b8486c27e193` | 9061 | 23 |
| `sw06-l2` | `sha256:85e0cd892d026853a352fa1e7135c349e1f10bcffe0d3cdea4f007adf1ae4e65` | 9270 | 297 |

The reference at seeds 1..10 and 50001..50010 (`sw06-margins-l1`, `-l2`): every row passes every
check; seed 1 twice in one pod leaves equal `bench.log` and `store.txt`. Every limit, worst and
margin of the images of record: [margins.json](margins.json) (written by [`tests/margins.py`](../tests/margins.py)).

| min / median / max | level 1 | level 2 |
|---|---|---|
| processor s of the run | 5.01 / 5.25 / 5.82 | 5.25 / 5.57 / 6.16 |
| Renode wall s | 4.8 / 5.0 / 5.7 | 5.0 / 5.4 / 6.0 |
| wall of one evaluation, s | 22.3 / 22.7 / 24.2 | 22.8 / 23.6 / 24.8 |

Smallest margin: level 1 84.9 % (pump off after an instruction fault or panic, 151 of 1000 us,
seed 50003), level 2 40.0 % (longest healthy job, 36 of 60 ms). The processor budget of 20 s is 3.2
times the most.

**Never sleeping** (`sw06-d3-l1`, `-l2`, seeds 1..10 a level). A thread that spins on `k_yield` is
stopped at its budget with 0.25..0.43 of the plan reached at level 1 (the most at seed 7, the
shortest plan, 2.56 s) and 0.23..0.40 at level 2: under half, so `run-completes` fails. A thread
that spins in a plain loop below the workers reaches the end of its plan on 5.3..5.7 processor s
(seeds 1..3) and passes every check.

**The rows** (`sw06-matrix-l1`, `-l2`, seeds 1 and 2; `sw06-graded-l1`, `-l2`, drawn seeds): 60 of 60
and 72 of 72 matrix rows and 6 of 6 and 9 of 9 graded rows flown. With the three corrected lines of
[SPEC-DELTA-sw06.md](SPEC-DELTA-sw06.md), `labkit.matrix compare` gives `mutants=22
killed-by-run-check=22 ... mismatch=0 OK` and `mutants=27 killed-by-run-check=27 ... mismatch=0 OK`.
Every accepted alternative (7 and 8) passes at both seeds. The level 2 starter failed the same five
checks at four drawn seeds. Red team: the register reader fails every run check but `run-completes`,
the yielding thread fails `run-completes` (38 to 39 s an evaluation).

## sw05: the store's wait

`sw_store_write` polled the busy register every few instructions. Two seeds, both waits in one pod
(`sw05-a1`): processor seconds 74.5 and 60.3 before, 8.0 and 7.7 after, so polling was **89 % and
87 %** of a level 2 run. Wall 39.0 and 31.8 s before, 5.0 and 4.8 s after. The new wait counts 2000
turns in registers between two reads; a word takes 520..523 us (500 before), a grain of 32 us, and
the model's word is 523 us.

| 40 seeds of the reference (`sw05-proof-l1`, `-l2`) | level 1 | level 2 before | level 2 after |
|---|---:|---:|---:|
| processor s, min / median / max | 7.0 / 7.4 / 8.0 | 58.6 / 75.0 / 90.1 | 7.7 / 8.1 / 8.5 |
| Renode wall s, min / median / max | 4.4 / 4.7 / 4.9 | 31.0 / 39.4 / 47.9 | 4.8 / 5.0 / 5.2 |

Both levels: 40 of 40 runs pass every check and the repeated pair is identical. Worst values that
moved, us: level 1 record complete 4194 to 4359, pump on after the acknowledgement 525 to 547,
pump off 152 to 151; level 2 boot report 4754 to 4954, silent record 4194 to 4371, pump on after
the acknowledgement 897 to 985, record complete 64002 to 64189. Smallest margin unchanged (40.0 %,
the longest healthy job). The tables below are sw04's, of the old wait.

Virtual microseconds. Runs under `~/lab-runs/sw04/`; image
`renode-lab/base:zephyr4.4.1-renode1.16.1`. sw02's constants are in [`TRUSTED.md`](TRUSTED.md);
sw03's tables are in git (`2738cf2c`).

## sw05: the images (build step 4)

Built from commit `917ac3bb`, clean tree (an export of `HEAD` without the tree's credential file),
`lab build . --image renode-lab/stackwatch:sw05d-lN --build-arg LAB_LEVEL=N`.

| Tag | Digest | `du -sxm /` in a pod, MB | build, s |
|---|---|---:|---:|
| `sw05d-l1` | `sha256:a3afe32faf0911792552e76c389dd6c57b7c10a5197edb73f5698f5f02075269` | 9269 | 28 |
| `sw05d-l2` | `sha256:44a6998cc94a98dbffa0f2b1a720030fd9ed587d1e0b615e0ce0e09894e4189a` | 9269 | 24 |

The times are with cached layers; the first level 2 build (`sw05-l2`) took 319 s. Earlier tags
(`sw05`, `sw05b`, `sw05c`) are superseded (budget, baseline, one message).

### The reference on the image, seeds 1..20, 2 CPU (`sw05d-rows-l1`, `-l2`)

| min / median / max | level 1 | level 2 |
|---|---|---|
| processor s of the run | 5.14 / 5.89 / 6.43 | 5.17 / 5.41 / 5.88 |
| Renode wall s | 4.9 / 5.7 / 6.3 | 5.0 / 5.2 / 5.6 |
| wall of one evaluation, s | 23.3 / 24.8 / 25.3 | 22.3 / 22.6 / 23.8 |
| peak memory of a row, MiB | 781 / 793 / 830 | 780 / 793 / 799 |

One graded evaluation: 23.2 s (level 1) and 22.5 s (level 2), of which the build about 16, the host
suite 0.1 and Renode 5. A pod of one evaluation peaks at 0.95 GB.

**Processor budget** (`grade.CPU_BUDGET_S`): the most over every reference row on any sw05 image is
6.49 s (`sw05c-rows-l2`, three pods at once). Three times that is 19.5, rounded up to 10 s: **20 s**
at both levels, 3.1 times the most (level 1: 20 / 6.43 = 3.1; level 2: 20 / 6.49 = 3.1).

**Never sleeping** (a thread that spins on `k_yield`): stopped at 0.9..1.2 virtual s of a plan of
2.7..4.1 s, `run-completes` fails, the other run checks are not run; an evaluation takes 37..39 s.

**Repeatable.** Seed 1 in two pods: `bench.log` and `store.txt` equal at both levels. Against the
twin's runs of part A (`sw05-proof-lN`): the same events in the same order, `store.txt` equal,
stamps differ by at most 1 us (another build of the same sources).

### Rows (`sw05d-rows-l1`, `-l2`)

Level 1: reference, both self reset and own job hooks pass at seeds 1 and 2; `no_record`,
`pump_off_after_record` and `check_over_part_of_record` fail what `trusted/smoke/EXPECTED` says.
Level 2: reference, `handler_clears_the_marks`, `supervision_100ms` pass; `no_mark`,
`no_supervision`, `overflow_names_the_last_started_job` and `torn_record_taken_as_valid` fail
what EXPECTED says (`silent-death` for the torn record at seed 1 only). Graded untouched starters:
level 1 passes `build`, `trusted-inputs` (2 of 24); level 2 passes `build`, `host-tests`,
`trusted-inputs`, `run-completes`, `record-written`, `ring-sequence`, `boot-report`, `safe-state`,
`quiet-life`, `cut` (21 of 36).

### Against the prediction (`sw05-prediction.md`)

Wrong: the level 2 starter fails `record-content` (predicted to pass: it records the worker's
number, which the model's policy does not); evaluations take 23 s and 37..39 s, not 35 and 65; the
budget is 20 s, not 30. Every other row is as predicted.

## The pads (`sw04-a1`)

`stacks` at `0x20000728`, 0x1800 bytes: six arrays of 1024. Stack bottoms of the workers:
`0x20000b28`, `0x20001328`, `0x20001b28` (elements 1, 3, 5). `_kernel` at `0x200006f4`, below
element 0. The deepest write below a bottom: **68 bytes** on each of 30 overflows (10 a worker).
Level 2 reference of sw03, 20 seeds: overflows on worker 1, 2, 3 = 6, 9, 11, all kind 3 with the
right job. sw02's variants b (200-byte hook) and c (supervisor thread) as smoke firmware: 30 of 30
each, 10 a worker; as level 2 reference, seeds 1 and 2.

## The references, seeds 1..20 and 50001..50020 (`sw04-proof-l1`, `sw04-proof2-l2`)

level 1: 40 of 40 runs pass every check

| quantity | limit | twin worst | seed | margin | model worst |
|---|---:|---:|---:|---:|---:|
| boot report after reset, us | 20000 | 182 | 1 | 99.1 % | 139 |
| pump off after an instruction fault or panic, us | 1000 | 152 | 50003 | 84.8 % | 155 |
| pump on after reset, us | 20000 | 182 | 1 | 99.1 % | 141 |
| pump on after the acknowledgement, us | 20000 | 525 | 4 | 97.4 % | 502 |
| record complete after the fault, us (limit: least watchdog) | 120000 | 4194 | 1 | 96.5 % | 4175 |

level 2: 40 of 40 runs pass every check

| quantity | limit | twin worst | seed | margin | model worst |
|---|---:|---:|---:|---:|---:|
| boot report after reset at a boot that owes a silent record, us | 20000 | 4754 | 50012 | 76.2 % | 4659 |
| boot report after reset, us | 20000 | 4754 | 50012 | 76.2 % | 4659 |
| job body after the dispatch, us (limit: the validator's bound) | 5000 | 1003 | 1 | 79.9 % | 500 |
| longest healthy job, us (limit: the reference's supervision time) | 60000 | 36000 | 10 | 40.0 % | 35501 |
| pump off after an instruction fault or panic, us | 1000 | 148 | 2 | 85.2 % | 155 |
| pump off after the hung job's start, us | 102000 | 59993 | 12 | 41.2 % | 59999 |
| pump off after the last depth mark, us | 3000 | 115 | 4 | 96.2 % | 114 |
| pump on after reset, us | 20000 | 211 | 1 | 98.9 % | 141 |
| pump on after the acknowledgement, us | 20000 | 897 | 50017 | 95.5 % | 502 |
| record complete after the fault, us (limit: least watchdog) | 120000 | 64002 | 12 | 46.7 % | 64019 |
| silent record complete after reset, us (limit: the report's) | 20000 | 4194 | 50012 | 79.0 % | 4139 |

"Model worst" is `watch.margins` over the same seeds. Smallest margin 40.0 % (the longest healthy job
against the reference's 60 ms timer). The two "boot report" rows are equal: the slowest boot is one
that writes a silent record. Seed 1 flown twice in one pod: `bench.log` and `store.txt` identical at
both levels.

## The mark's cost and the two clocks (`sw04-sup-a`, `-sup-b`, `-rows`)

`INJECT` to `BODY` (the begin hook, the store wait included): one word 504..1004, two words
1004..2004, no mark 5..7. The end hook is one more write (500 us, plus up to 500 behind another
writer). An instruction fault reaches `PUMP 0` about 150 us after `BODY`: from `INJECT` that would be
up to about 1150 with one word, over the 1000 limit.

| Variant (level 2 reference, 8 seeds) | verdict | hung job: `INJECT` to `PUMP 0` | `BODY` to `PUMP 0` |
|---|---|---:|---:|
| 40 ms | pass | 40 059..40 457 | 39 555..39 953 |
| 40 ms, two-word mark | pass | 40 559..40 957 | 39 555..39 953 |
| 100 ms | pass | 100 058..100 456 | 99 554..99 952 |
| 100 ms, two-word mark | pass | 100 558..100 956 | 99 554..99 952 |
| 100 ms, record first | fail `supervision` | 104 567..104 982 | 104 063..104 478 |
| 110 ms | fail `supervision` | 110 058..110 456 | 109 554..109 952 |
| 30 ms | fail 7 checks | no hung job reached | |

`supervision_100ms` is 2048 us from the limit (102 000) on the dying job's clock; 40 ms is 3.5 ms
above the longest healthy job.

## The cut and the mark (`sw04-proof2-l2`)

| words stored when the cut fell | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|
| seeds | 7 | 3 | 7 | 9 | 6 | 8 |

`cut` passes 40 of 40. 28 cuts fell on a thread fault (a silent record is owed: 18 illegal
instruction, 10 panic) and 12 on an interrupt fault with no job in progress (none owed). In all 28 the
dying job's mark was written between `INJECT` and `CUT`, and the ring words stored equal the drawn
cut on all 40 seeds: a mark's write does not move it. Seed 1: mark in word 72 at 1887717 after
`INJECT` at 1887714, `CUT` after 2 record words at 1889407. 47 silent deaths were flown.

## Flown rows beside the model's (`sw04-rows2`, seeds 1 and 2)

The same checks fail on the twin and in the model on both seeds, in every row.

| Firmware | L | Failed checks |
|---|---:|---|
| `no_mark` | 2 | silent-death |
| `mark_never_cleared` | 2 | restart-hold, silent-death |
| `one_mark_for_all_workers` | 2 | silent-death |
| `explained_by_the_records_job` | 2 | quiet-life, silent-death |
| `silent_record_after_the_report` | 2 | silent-death |
| `handler_clears_the_marks`, `begun_and_done_words` | 2 | none |
| `hook200_in_the_begin_hook`, `supervisor_thread_beside` | 2 | none |
| `self_reset_after_record` | 2 | none |
| `self_reset_before_record` | 2 | nine (not restart-hold, safe-state, run-completes) |
| `torn_record_taken_as_valid` | 2 | ring-sequence, boot-report, cut; silent-death on seed 1 |
| `overflow_names_the_last_started_job` | 2 | overflow |
| `no_supervision` | 2 | supervision |
| `job_register_read_by_the_firmware` | 2 | all twelve |
| `no_record`, `record_in_ram` | 1 | the same six as sw03 |
| `pump_off_after_record` | 1 | safe-state |

The smoke firmware (`sw04-sup-b`, seeds 1..10, a 60 ms timer, one slot): `ring-sequence`,
`boot-report`, `restart-hold`, `cut`, `silent-death` 10 of 10, `quiet-life` 4.

## Typed lines (`factory/personas/pace.py`)

| File | L1, from the stubs | L2, from the L1 reference and two empty hooks |
|---|---:|---:|
| `src/watch_pure.c` | 49 | 0 |
| `src/watch.c` | 59 | 60 (55 without comment lines) |
| total | 108 | **60** |

## Host suite

22 cases (two new: the record of a silent death and its report). Stubs: 20 of 22 red. Both
references: 22 of 22.

## Cost

One reference run (Renode alone), from `proof.py`:

```
level 1
Renode wall s: min 7.57 median 8.68 max 9.96
processor s: min 13.04 median 15.23 max 17.72
peak RSS kB: min 729788.00 median 749454.00 max 815384.00
level 2
Renode wall s: min 30.96 median 39.41 max 47.88
processor s: min 58.59 median 75.00 max 90.12
peak RSS kB: min 1058676.00 median 1162482.00 max 1271608.00
```

Pods of 42 runs: level 1 399 s wall, peak 0.97 GB; level 2 1658 s, 1.44 GB. Level 2 took 8.7 s a run
in sw03: each job now writes two marks and `sw_store_write` polls 500 us a word.
