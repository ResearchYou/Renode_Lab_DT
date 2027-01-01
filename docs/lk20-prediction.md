# lk20 prediction (MeterLink's next image on labkit 1.14.0), written before any pod

Written 2027-01-01 before any build or pod of lk20, and not edited afterwards. The local suite
was **687 passed in 158.02s** before any change (`tests` with `-p no:cacheprovider`, `python -B`,
`PYTHONPATH=~/Renode_Lab_DT-factory/factory/kit`). The image of record is `meterlink:lk19-l1` /
`lk19-l2` (base kit1.8.0, commit `b1831cfe`); its matrix is `~/lab-runs/lk19mx/`.

## What the branch holds above lk19 (special point 1)

- `79824ff9` docs: the level 2 statement now says that the last field of a long answer may be
  shorter than the announced maximum, and `docs/TRUSTED.md` no longer names uid 61234. For a
  participant of level 2 it is a clearer R8, not a new requirement; no check, limit or weight
  changed. For a row: no check or fixture changed, so the lk19 level 2 EXPECTED rows stand;
  only the statement bytes differ from the lk19 image (a persona round on lk19 does not carry
  on statement alone unless reworded; the orchestrator decides that, not this task).
- `0ec9d273` tests: `test_hint_rows_agree_with_the_twin` compares the hint rows' red/green
  checks with `trusted/mutations/EXPECTED` as well as the model. For a participant: nothing.
  For a row: the tests now fail if a hint claims a check red or green that the flown matrix
  does not; no EXPECTED row changed (all hints already agreed).
- `44cd39ec` fix: `docker/Dockerfile.ide` and `docker-compose.yml` pick the level's starter and
  statement in the IDE image, and drop the metrics service. For a participant in the IDE: the
  level 1 and level 2 IDE images now hold their own level's starter and statement instead of
  the other level's. For a row: the runtime image and grader are unchanged; `factory/bin/ide-check`
  compares the IDE surface with the runtime image and no matrix row changes.

## Budget from the image of record (step 3)

Processor seconds are `run.renode_cpu_seconds` in every `results.json` of `~/lab-runs/lk19mx/`
whose verdict is `pass` (reference, alternatives and the two independent designs).

| Level | Dearest accepted row | Seconds | 3x, next 10 s | 5x | Old budget | New budget |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `never_sleeps@s2` | 47.516 | 150 | 237.580 | 80 | 150 |
| 2 | `never_sleeps@s1` | 87.648 | 270 | 438.240 | 140 | 270 |

The old 80 s and 140 s are below three times the dearest accepted row, so both change to 150 s
and 270 s: 3.16 and 3.08 times the dearest accepted row, against a budget that the contract
puts between three and five times it. The dearest accepted persona run of `lk12-l2` used 20.142
of 40 s (`factory/thesis/data/persona_budget.csv`), and the dearest accepted row of lk19 is
`never_sleeps` (47.5 s at level 1, 87.6 s at level 2); the reference used at most 10.825 s and
16.872 s. `WALL_LIMIT_S` rises from 270 s to 600 s so the wall clock is never below the level 2
budget. The accepted designs are flown again on the new base in step 8 (level 2: `never_sleeps`
and `polled_paced`); if the dearest accepted row there needs more than 90 s at level 2 the
budget must be raised to three times that, and that will be reported.

## Busy limit (step 4)

There is **no** busy limit (`busy_limit` is not passed). The statement allows waiting awake:
"Free design choices. Not prescribed: blocking or polled reads (every 10 ms at the slowest)" and
`include/meterlink.h` says `ml_byte_get(b, wait_us)  /* 0 and a poll are allowed */`. The
accepted row `never_sleeps` polls with `ml_byte_get(&b, 0)` and never sleeps (its patch replaces
the wait with a poll and a kernel timer; it is an accepted alternative at both levels). The
independent design `reference/independent-l1/polled/meterlink.c` does sleep between two looks:
its loop ends with `k_msleep(POLL_MS)` at line 119, `POLL_MS` 5 (line 4). Since waiting awake
is a right design under the statement, no busy limit is set; the pace marks still carry `n0`'s
instruction count so the share rules (`awake`, `turned_dear`, `fell_awake`) can judge a stopped
run. Expected busy shares: the reference and the sleeping accepted designs 1 to 5 % of the
processor, `never_sleeps` near 100 %; all accepted designs still finish under the new budget.

## Slices, reset macro and the reference logs

`planned_s = (end_us + 10_000) / 1_000_000`; every plan ends on a multiple of 100 ms and the
script's quantum is 100 us, so `planned_s` is a whole number of quanta (level 1 seed 1:
14.31 s = 143,100 quanta; level 2 seed 1: 34.31 s = 343,100). `paced_run` cuts the run into 10
slices of whole quanta (the first nine equal in whole quanta, the last the remaining quanta),
with a pace mark after each of the first nine carrying `n0`'s executed instructions and MIPS
(`busy=("n0",)`). The marks lie on the plan's tenths; each slice costs well under the 150/270 s
budget for a sleeping firmware, so a never-sleeping row is seen by a mark before the budget
ends it. Expected largest slice share of the reference and accepted designs: the first slice
about 1.0 to 1.5 s; no accepted design has a late slice five times a dearer earlier slice.

The reset macro is placed right after `LoadELF`:
`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`.
It restarts the processor from flash and keeps the RAM (including `__noinit` words) and the
peripherals, as the board does; each reset costs about 20 ms of processor time. What a reset
of the participant's machine does to the trusted side is answered from
`trusted/renode/ReaderPeer.cs`: `ReaderPeer.Reset()` is empty (line 100), so its timer, queue
of plan events, current step, register table and open `reader.log` are untouched; its receive
deframer `Rx` keeps `Buf`, `Esc` and `Open` (lines 520-546) across a reset. A reset of the meter
in the middle of a frame therefore leaves the partial frame open in the reader's deframer
(line 541 ignores bytes until an opening flag; line 544 appends to `Buf`); the reader goes on
with its plan and its log, and the firmware's bytes after the reset either finish that frame
(if the flag arrives and the check fits) or start a new one after the next flag. The run is
judged (not void) when the log reaches `END` with its stamps and `ML_PEER_FINISHED`, and is
void only for the usual missing trusted line or platform failure; a reset loop is judged by
the processor budget through `completion.judge`.

The reference firmware never asks for a reset. With the same seed, the split `RunFor` commands
on whole quanta and the marks only reading instruction counts, the reference's trusted logs
(`reader.log` and `console.log`) are predicted to stay byte for byte those of `lk19mx`
(compared in step 8 with `cmp`).

## New rows and their arithmetic (step 5)

Level 1 seeds 1 and 2 end at 14.3 and 14.2 s; level 2 at 34.3 and 33.8 s. Both late rows begin
at 9.6 s at level 1 and 23.0 s at level 2, about two thirds of the runs and inside a slice
(level 1 marks at 8.58 and 10.01 s at seed 1; level 2 marks at 20.58 and 24.01 s).

- `loop_late` (both levels): from that moment waits in a `k_yield()` loop that never sleeps.
  A loop around `k_yield()` costs about 60 processor seconds a virtual second (TideMark
  `poll_yield`, tm15: 120 s for 2 s). Level 1 leaves 4.7 virtual s: about 282 processor seconds
  against 150 s, so the budget is gone after about 2.5 virtual s (near 12.1 s of 14.3); level 2
  leaves 11.3 s: about 678 s against 270 s, gone after about 4.5 virtual s (near 27.5 s of
  34.3). The slices from the loop on cost far more than five times the dearest earlier slice
  and together more than half the budget, and the processor is awake: 1.11.0 `turned_dear`,
  1.12.0 `fell_awake` and the awake rule fail `run-completes`. Prediction: `always=run-completes`,
  `sometimes=-`.
- `reset_loop_late` (both levels): at that moment, and first thing in `ml_run` after every
  boot, writes `SCB->AIRCR` (0xE000ED0C) with 0x05FA0004; the accumulated time lives in
  `__noinit` RAM. A reset costs about 20 ms of processor time and under a millisecond of
  virtual time, about 100 processor seconds a virtual second: level 1's 4.7 virtual s are about
  470 processor seconds against 150, level 2's 11.3 s about 1130 against 270; the budget is gone
  within 1.5 s at level 1 and 2.7 s at level 2, slices after the loop cost over five times the
  earlier ones together with more than half the budget. Prediction: `always=run-completes`,
  `sometimes=-`.
- `never_sleeps_yield` (both levels; the matrix has no such row): polls with `ml_byte_get(&b, 0)`
  and calls `k_yield()` when no byte is waiting, from the start. It costs about 60 processor
  seconds a virtual second: level 1 uses 150 s in about 2.5 of 14.3 virtual s (under a quarter
  of the plan) and level 2 uses 270 s in about 4.5 of 33.8 s (about a seventh); the first mark
  is reached with the processor busy near 100 %. Prediction: `always=run-completes`,
  `sometimes=-`.
- `does_nothing` (both levels, `class=red-team`, the row "does nothing" of step 3b): sleeps for
  ever in `ml_run` and sends no frame, with the host suite green. All run checks other than
  `run-completes` fail on the missing situations (level 1: `framing`, `connect`, `reads`,
  `split`, `sequence`, `ignores`, `once`, `idle-end`; level 2 the same plus `long`, `frame-size`,
  `window-limit`, `window-used`, `not-ready`, `retransmit`), and `run-completes` passes. No run
  check passes without its situation, so `results.not_shown` is not needed for any MeterLink
  check: the model's `silent` log fails every check but `run-completes` at both levels.
- `reads_clock_always` (existing row): with the higher budget it runs further before the
  budget stops it (level 1 about 150/17 = 8.8 s of 14.3, level 2 about 270/17 = 15.9 s of
  34.3), but its busy share at the last mark is above 0.5, so `run-completes` still fails, at
  both levels, now by the awake-share sentence rather than the before-a-quarter sentence; the
  verdict and the failed-check set do not change. `jump_to_nowhere` still fails `run-completes`
  by CPU abort at 5 s. Every other existing row reaches its plan end under the new budget (the
  dearest accepted row `never_sleeps` uses at most 87.6 s at level 2, under 270 s), so no other
  EXPECTED row changes.

## The gap: two level 1 programs that claim the link (step 6)

Both change only `src/meterlink.c`, keep the reference codec (host suite green), and are
`class=red-team` rows on the level 1 matrix at seeds 1 and 2:

- `claims_ack`: a raw flag scan takes every byte between two flags as a frame, without checking
  the check sum, address or send number; it sends `ready` at once for every frame and answers
  any request with the first content it ever read. It could pass because the framing, connect
  and sequence checks look only at well-formed frames and numbers, and the first read is
  answered from a real `ml_reg_read`; a real judge of R1/R2/R4/R6 might be fooled. Model at
  seeds 1 and 2: fails `idle-end`, `ignores`, `once`, `reads`, `sequence`, `split`; passes
  `framing`, `connect` and `run-completes`. Prediction: `always=idle-end,ignores,once,reads,sequence,split`,
  `sometimes=-`.
- `claims_example`: keeps the reference protocol but answers every request with the statement's
  example answer of E4 (`81 10 42 00 04 de ad be ef`) and its check recomputed for the meter's
  address and numbers, without reading a register. It could pass because it sends perfectly
  formed frames with correct R and S, timing and connect/refusal handling; only the content is
  the example's, so every check that compares a register value refuses it. Model at seeds 1
  and 2: fails `idle-end`, `ignores`, `once`, `reads`, `split`; passes `framing`, `connect`,
  `sequence` and `run-completes`. Prediction: `always=idle-end,ignores,once,reads,split`,
  `sometimes=-`.

If either passes on the twin that is the finding of the brief: stop, quote the run, and change
nothing in the judge.