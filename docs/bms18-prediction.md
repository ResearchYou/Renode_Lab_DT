# bms18 prediction (written before any pod)

Kit base is `kit1.14.0` (labkit 1.14.0). The requirements, limits, weights and stimulus of
every check are unchanged. This image adds ten pace marks with n0's executed instructions,
a reset macro for n0 after its `LoadELF`, a busy limit of 0.6, a budget of 860 s, and four
rows that never sleep or loop late. `docs/INSTRUCTOR.md` and `docs/SCENARIO.md` follow.

## Budget, from the passing rows of `bms17mx`

Processor seconds are `cpu_seconds` of each passing row's `output/renode.json` (63 passing
rows: 9 reference and 12 accepted rows at each level).

| Level | Reference, dearest | Accepted, dearest | Row |
|---|---:|---:|---|
| 1 | 227.044 s (`reference@s105`) | 284.826 s | `f5_next_slot@s7` |
| 2 | 227.677 s (`reference@s105`) | 285.872 s | `f5_next_slot@s7` |
| 3 | 227.978 s (`reference@s105`) | 285.909 s | `f5_next_slot@s7` |

The dearest accepted design of all levels is 285.909 s. Three times that is 857.727 s;
rounded up to the next 10 s, as the contract asks, the budget is **860 s** (old: 1200 s).
The wall limit stays 1500 s, above the budget. 860 / 285.909 = 3.008 times the dearest
accepted design, and 860 / 227.978 = 3.77 times the dearest reference.

`early_end_flood` is the only existing row that reaches the processor budget. In bms17 it
was stopped at about 11.7 s of 41 s after 1200 s (it floods the chain from 10 s on, so
about 750 processor seconds per virtual second in that stretch). With 860 s it stops after
about 1.15 s more virtual time, at about 11.2 s of 41 s: still less than half of the plan
(20.5 s), so it still fails `run-completes` by the half-plan rule, `always=run-completes`.
`jump_to_nowhere` is unchanged: a CPU abort at 5 s, exit 154, `always=run-completes`.
Every other existing row, including all reference, accepted and starter rows, reaches the
end marker; none of their logs changes, and none is expected above a few percent busy.

## Expected busy shares and the 0.6 limit

n0 sleeps in `k_sleep` between its 10 ms tick and its 100 ms slot, so its executed
instructions are a small fraction of the target's maximum. From the measured references of
the other Zephyr scenarios (GridSync 0.36 %, AquaLine about 1 %) I expect the reference and
all six accepted designs of VoltChain to lie between 0.2 % and 2 % at every mark and in
every slice; the dearest accepted design should be well below 6 % (ten times under the
60 % limit is the contract's floor for the limit). If the measurement pod shows a dearest
accepted share above 6 % the limit is too low and the work stops and reports; if it is
under 6 %, 0.6 lies at least ten times above it.

## The four new rows at every level (host twin excluded, as for `jump_to_nowhere`)

The twin has no processor seconds, no addresses and no reset, so all four are judged on
Renode only. All four are predicted `always=run-completes sometimes=-`.

- `never_sleeps`: the main loop polls the clock and never sleeps (`k_sleep` removed). A
  clock-polling loop is about 95 % busy in GridSync (`busy_poll`: 95.6 %), so the busy
  limit stops it at the first pace mark at or after 1.0 s, 4.1 s, exit 155. Its report
  sentence: the simulation was stopped at 4.1 s of 41 s, the processor of n0 was busy about
  95 % of the time, the limit is 60 %. It fails `run-completes`.
- `never_sleeps_yield`: the same polling loop around `k_yield()`. Such a loop costs about
  60 processor seconds a virtual second in TideMark (`poll_yield`: 120 s for 2 s). The
  first mark at 4.1 s costs about 246 processor seconds, below 860, so the mark is reached
  with a busy share near 100 % (a `k_yield()` loop stays awake) and the busy limit stops
  it at 4.1 s, exit 155. If the loop is slower than about 200 processor seconds a virtual
  second the budget stops it before a mark, below half of the plan, still a fail. Either
  way `run-completes` fails.
- `loop_late`: the reference runs normally until 27333 ms (two thirds of 41 s, inside the
  slice between the 24.6 s and 28.7 s marks and not at a mark), then waits in a loop that
  calls `k_yield()` and never sleeps. A plain loop that only reads the clock costs about
  3 processor seconds a virtual second and would need only 3 x 13.667 = 41 s, reaching the
  end marker at a tenth of the budget and failing for missing lines; `k_yield()` costs
  about 60 s a virtual second, about 820 s for the 13.667 s left. The reference has spent
  about two thirds of its own 228 s, about 150 s, so about 710 s of the 860 s budget
  remain: the budget is gone after about 11.8 virtual seconds, at about 39.1 s of 41 s,
  before the end marker (exit 152). The slices after 28.7 s cost about 246 s each against
  about 25 s before, and them with the open stretch cost over half the budget (>=430 s),
  so labkit.completion's `turned_dear` blames the firmware: fail `run-completes`.
- `reset_loop_late`: from 27333 ms the reference writes `SCB->AIRCR` (0xE000ED0C) and again
  as the first thing after every boot; the accumulated time lives in `__noinit` RAM, which
  the reset keeps. A reset costs about 20 ms of processor time and under a millisecond of
  virtual time (TurnKeeper: 1019 resets in 0.2 s), about 100 processor seconds a virtual
  second, so the 13.667 s left would need about 1367 s against the 710 s remaining: the
  budget is gone after about 7.1 virtual seconds, at about 34.4 s of 41 s (exit 152). The
  finished slice 28.7-32.8 s costs about 410 s and the open stretch about 160 s; with
  earlier slices at about 25 s `turned_dear` blames the firmware: fail `run-completes`.

The reset macro for n0 is `macro reset "sysbus.cpu VectorTableOffset 0x08000000;
sysbus.nvic Frequency 168000000"`, placed after n0's `LoadELF`. It does not load the ELF
again, and Renode keeps flash and RAM over a reset. The role word at 0x080FC000 is in the
STM32F4's 1 MiB flash (0x08000000 to 0x080FFFFF), so it outlives a reset of n0; a reset
restarts the firmware from flash with the RAM (including `__noinit` words) as it was.

## Slices and marks

`gen_resc.py` keeps the phase `RunFor` before the six-machine script's full run as it
was, and cuts the 41 s run with `Resc.run_for(41, marks=10, busy=("n0",))`. The 41 s are
410,000 quanta of 100 us, divided into 10 slices of 41,000 quanta = 4.1 s each: every
slice is a whole number of quanta and the last slice has no remainder. Nine `LABKIT-AT`
marks are written between the slices (at 4.1, 8.2, ..., 36.9 s), each with n0's executed
instructions and MIPS.

## What the measurement pod (after this prediction) must show

One pod, level 3, seed 7, reference and the six accepted designs with marks and without a
busy limit: the busy share of n0 at every mark and in every slice, the largest slice
share, and whether 0.6 lies at least ten times above the dearest accepted design. At the
same seed, all five trusted logs (n1..n5) must equal the logs of the bms17 row byte for
byte; if not, the first differing byte and why. The measured numbers are appended below
after the pod.

## Measured (bms18-meas, level 3, seed 7, marks and no busy limit)

Image `renode-lab/bms:bms18m-l3` (digest `sha256:ad49f05cf0a8eb0cfa48046d8a2c46e8f6076727b8e2efb6b75cd3a20d73827a`),
resolved from `base:...-kit1.14.0` plus the kit1.14.0 base. Seven rows, all pass, seed 7,
phase 85200 us, 41 s plan.

| Row | Processor s | n0 busy at last mark | n0 busy last slice | Largest n0 slice share |
|---|---:|---:|---:|---:|
| `reference@s7` | 248.211 | 1.357 % | 1.392 % | 1.451 % |
| `f5_next_slot@s7` | 246.471 | 1.374 % | 1.374 % | 1.439 % |
| `limits_from_last_slot@s7` | 248.710 | 1.392 % | 1.392 % | 1.451 % |
| `opens_two_slots_later@s7` | 246.068 | 1.392 % | 1.392 % | 1.451 % |
| `precharge_polled_every_50ms@s7` | 248.019 | 1.393 % | 1.393 % | 1.451 % |
| `read_all_after_11ms@s7` | 245.944 | 1.386 % | 1.386 % | 1.444 % |
| `status_every_500ms@s7` | 236.580 | 1.362 % | 1.362 % | 1.422 % |

n0's slice busy shares of the reference are 1.264, 1.351, 1.362, 1.451, 1.343, 1.383,
1.335, 1.334, 1.392 %; the mean of the first k slices is its share at the k-th mark:
1.264, 1.307, 1.325, 1.357, 1.354, 1.359, 1.355, 1.353, 1.357 % (the kit's `busy` at the last
mark is 1.357 %). The dearest accepted design is 1.451 % in a slice and 1.393 % at its last
mark; 0.6 lies 41.4 times above the dearest accepted slice share and 43.1 times above its
dearest last-mark share, over the contract's ten times. The predicted range (0.2 to 2 %) was
right; the reference is busy about 1.4 % of the time.

The full logs of the reference of this pod were not copied back (`--full-output` was not
passed); the rows pod (`bms18-rows`) includes the reference@s7 row with full output and its
n1..n5 logs are compared byte for byte with the bms17 level 3 `reference@s7` logs.

## Measured rows (bms18-rows, level 3, seed 7, image bms18-l3b)

Image `renode-lab/bms:bms18-l3b` (digest `sha256:3171a104087967285f9fe96d0a96dfc205a8c5bfbaffddb04e45d42b9f79c3f1`).

| Row | Verdict | Failed checks | CPU s | n0 busy at last mark | Largest slice | Stopped at |
|---|---|---:|---:|---:|---:|---:|
| `reference@s7` | pass, 34/34 | - | 248.920 | 1.357 % | 1.451 % | end (41.0852 s) |
| `never_sleeps@s7` | fail | `run-completes` | 36.849 | 85.455 % (first mark only) | 85.455 % | 4.1852 s, exit 155 |
| `never_sleeps_yield@s7` | fail | `run-completes` | 183.430 | 85.457 % (first mark only) | 85.457 % | 4.1852 s, exit 155 |
| `loop_late@s7` | fail | `run-completes` | 860.107 | 26.848 % | 100 % | 39.81 s, exit 152 |
| `reset_loop_late@s7` (first patch) | fail | `measure-rate,limits-rate,contactor-under-load,limits-table,thermal,soc-accuracy` | 398.428 | 0.914 % | 0.0 % (reset count) | end (41.0852 s) |

Corrections from the flight:
- `never_sleeps` and `never_sleeps_yield` were stopped at 4.1852 s (the first mark is after the
  85.2 ms phase run) with busy share 85.5 %, not 95.6 / 100 %; both fail `run-completes`, as
  predicted. `never_sleeps_yield` cost 183 s to 4.185 s (43.7 processor s a virtual second).
- `loop_late` stopped at 39.81 s (not 39.1 s), with the `fell_awake` sentence: busy 100 % from
  28.8 s on and 620 s of the budget after it; `always=run-completes` confirmed.
- `reset_loop_late` (first patch: check at `main`) reached the end at 398.4 s of the 860 s budget:
  the 27,316 resets over 13.67 s are one full Zephyr boot (0.5 ms) each, and each reset cost about
  8 ms of Renode processor time, about 11 processor s a virtual second, not 100. It failed the
  missing-line checks instead of `run-completes`. A `SYS_INIT(PRE_KERNEL_1)` early-reset version
  (`bms18-reset`) reached the end at 314.1 s: the early hook ran before the banner, 0.5 ms of boot
  each time was still too much virtual time, and the reset instruction counter hid the loop from the
  busy shares; a k_yield wait of 200 ms between resets (`bms18-reset2`) did use the budget (860.06 s
  at 40.3 s) but `turned_dear` saw the partial slice where the loop began (90 s) against late
  slices of 213 s (< 5 times) and voided the stop. The final patch (`bms18-reset4`) sets the
  `__noinit` flag at 27.333 s and, on every boot, waits 10 s in a `k_yield()` loop before writing
  `SCB->AIRCR` again (a time check every 256 yields); the resets are 10 s apart, the last slice
  before the stop has busy 100 %, and the budget stops the run at 40.2 s. Verdict: fail
  `run-completes` alone, 860.160 s, 40.19 s reached, exit 152; the participant reads "the
  simulation was stopped at about 40.2 s of 41 s: with this firmware it used 860 s of processor
  time, the limit is 860 s. Until 28.8 s the firmware slept between its events. From there on the
  processor of n0 was busy 100 % of the time and used 644 s of the budget: something after that
  moment polls in a loop and never sleeps." Earlier patch versions of the same row, kept as
  evidence: `bms18-rows` (first patch, 398.428 s, reached the end), `bms18-reset` (`SYS_INIT`
  `PRE_KERNEL_1`, 314.140 s, reached the end), `bms18-reset2` (200 ms wait, 860.062 s at 40.3 s,
  void by `turned_dear`'s slice ratio) and `bms18-reset3` (10 s wait checking uptime every yield,
  839.221 s, reached the end 21 s under the budget). All are patch versions, not rows of the
  final matrix; the final `reset_loop_late.patch` is the one in `bms18-reset4`.

Reference trusted logs at seed 7, `cmp` against `bms17mx/l3-first/output/batch/reference@s7`:
n1..n5 all identical (`n1`..`n5`), and n0 console also identical.

## After the review (1 January 2027)

`loop_late` begins at 21.333 s instead of 27.333 s: it had stopped at 39.8 of 41 s, so a machine a tenth faster would have
reached the end. By the flown cost of 57 processor s a virtual second it now stops at about 34 s.

`reset_loop_late` is the plain loop again, every boot asks for a reset at once. The version with 10 s of `k_yield()` between
two resets was made to use the budget up and is `loop_late` under another name. The plain loop flew in
`bms18-rows`: 398 s, the end reached, six checks fail. That is a right verdict, and it is the row's expectation now.

`bms18-reset2` (200 ms of `k_yield()` between two resets) ended void although the firmware had used the budget up: each reset clears
the count of executed instructions, so no share shows it, and the slice the loop began in (90 s) hides the jump from 24 to 213 s. A gap of
`labkit.completion.turned_dear`, for the next kit.
