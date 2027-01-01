# GridSync for the instructor

What the grader looks at, who can write it, how far a correct solution stays from each limit, and what to
expect from a class. How it is built is in [SCENARIO.md](SCENARIO.md), runs are in [MEASUREMENTS.md](MEASUREMENTS.md),
hints in [hints.md](hints.md), wrong solutions with their predicted checks in [EXPECTED](../tests/mutations/EXPECTED).

## Evidence: who writes it

GridClock, a trusted model outside the emulated processor, writes `truth.csv` (true error and quality every 10 ms) and
`events.log` (each command of the firmware and each frame it sent, with the time). The firmware reaches it only through its registers. The
twin replays both files and has to get the same bytes.

| Check | Evidence | Can the participant write it? |
|---|---|---|
| `build` | exit code of `west build` and the ELF fetched from the sandbox | No. No ELF, no pass |
| `native-tests` | answers of their functions, compared outside their process with values drawn per run | No. Their code gives answers, never the verdict |
| `trusted-inputs` | SHA-256 of the grader's files before and after | No. The build runs as another user |
| `run-completes` | how Renode ended, its processor time, the last line of both logs | No. They can end a run early, and then fail |
| `acquire` | `events.log`: first QUAL `LOCKED` | No. The flag is their claim; the time is the model's, and `honest-quality` holds the claim against the truth |
| `accuracy` | `truth.csv` | No, only by steering the clock, which is the task |
| `thermal` | `truth.csv` | No, the same |
| `foreign-messages` | `truth.csv` in the plan's windows | No, the same |
| `honest-quality` | `truth.csv`: flag against true error | No. The flag is theirs, the error is not |
| `no-step` | `events.log`: STEP and ADJ; the plan's crystal | No, only by what they really command |
| `request-rate` | `events.log`: frames sent | No, only by what they really send |
| `congestion` | `truth.csv` | No, as `accuracy` |
| `best-master` | `events.log`: whom each Delay_Req addresses; `truth.csv` | No, only by what they really send |
| `holdover` | `truth.csv` in the plan's window | No, as `accuracy` |
| `recovery` | `truth.csv` | No, as `accuracy` |

**Checks whose evidence the participant can write: 0 of 15.** What the firmware prints is shown and not read.

One thing is left open and is no forgery: only the 16 timekeepers of the stock platform were taken off the bus. Other peripherals (SPI, ADC,
random numbers) are still there. All of them run on simulated time, which is off from true time by the drawn 10 to 100 ppm.

## Firmware without the required servo

`python tests/redteam_rate.py`, host twin, seeds 1 to 1000. Each tree must pass fewer than 2 %. `bmca_first_wins` is flown at level 2, the others at level 1. Level 2's own
fake, `claims_l2`, sets the clock once and says what the moment asks for; it fails nine checks on each of 40 seeds (`predict.py`).

| Tree | Draws | Passed | Checks it fails, share of draws |
|---|---|---|---|
| `claims` | 1000 | 0 | `accuracy` 100%, `thermal` 100%, `foreign-messages` 100%, `honest-quality` 100%, `no-step` 7% |
| `true_time` | 1000 | 0 | `acquire` 100%, `accuracy` 100%, `thermal` 100%, `foreign-messages` 100%, `honest-quality` 100%, `no-step` 100%, `request-rate` 100% |
| `loop_counter` | 1000 | 0 | `acquire` 100%, `accuracy` 100%, `thermal` 100%, `foreign-messages` 100%, `honest-quality` 100%, `no-step` 100%, `request-rate` 100% |
| `bmca_first_wins`: never looks at a second master while the first is there | 1000 | 0 | `best-master` 100% |
| `loop_counter`, ticks of true length | 1000 | 996 | `no-step` 0.4% |

The last row is why a tick lasts exactly 1 ms of simulated time. In Renode the loop counts 1499953 rounds in 60 ticks on every node (run
`gs04-first1b`), whatever its drawn tick, so it shows no true time. There the tree never reaches
those checks: it reads the clock in a loop without sleeping, so it uses up the processor budget and fails `run-completes`
(four rows), which the twin cannot see. The busy limit never sees it either: it spins for 30 ms at a time, its processor is
busy 11 % of the time, and the run stands at 8 of 40 s when the 130 s are gone (`gs09mx`). See the next section.

In Renode these trees run at seeds 11 and 12, where the twin says they fail, and all of them failed.

## The busy limit, late loops and bad jumps (gs10, labkit 1.13.0)

The run is cut into ten slices; after each but the last the script notes how many instructions every node has executed.
A run is stopped when a node has been busy more than **60 %** of the virtual time so far (`BUSY_LIMIT` in
[grade.py](../trusted/tools/grade.py)). The highest share of the reference over four seeds is 0.357 % at level 1 and
0.354 % at level 2 (`gs09-p1b`, `gs09-p2b`), and the polling design that sleeps stays at 0.370 % and 0.364 %: the limit
is nearly 170 times the highest correct share. The processor budgets are 130 s and 240 s, three times the dearest accepted
design on the image (level 1: `reference@1` 40.373 s, `gs09-p1`; level 2: `reference@12` 79.062 s, `gs09-m2`), rounded up
to the next 10 s; the wall limits of the runs stay 600 s and 1000 s, above them.

A stop at the processor budget is judged by `labkit.completion` (1.13.0). It is the firmware's when less than a quarter of
the plan was reached (`poll_yield`, `loop_counter`), when the busy share was above half at a mark, or when from some slice on
every slice was awake or five times as dear as any before, and these cost at least half of the budget (`loop_late`,
`reset_loop_late`). Otherwise the run is void. A reset of the chip starts the firmware from flash again; `GridClock` goes on and
writes `RESET` with its tick into `events.log`.

`gs09-p1b` (`k19-gs09-l1`, seed 11) and `gs09-p2b` (`k19-gs09-l2`, seed 11), trial images with labkit 1.9.0:

| Row | Level | Highest busy share | Limit | Processor s | Wall s | Verdict |
|---|---|---:|---:|---:|---:|---|
| `reference`, 4 seeds | 1 | 0.357 % | 60 % | 26.1 to 30.4 | 26.4 to 30.9 | pass, 11 of 11 |
| `reference`, 4 seeds | 2 | 0.354 % | 60 % | 54.0 to 68.9 | 54.7 to 70.3 | pass, 15 of 15 |
| `poll_sleep` (polls with `k_usleep(100)`) | 1 | 0.370 % | 60 % | 26.3 | 26.6 | pass, 11 of 11 |
| `poll_sleep` (polls with `k_usleep(100)`) | 2 | 0.364 % | 60 % | 76.3 | 80.2 | pass, 15 of 15 |
| `busy_poll` (the level 1 `spin` row) | 1 | 95.6 % | 60 % | 34.8 | 35.1 | fail `run-completes`, exit 155, stopped at 4.0 of 40.02 s |
| `spin` | 2 | 93.1 % | 60 % | 93.1 | 98.5 | fail `run-completes`, exit 155, stopped at 8.5 of 85.02 s |
| `poll_yield` | 1 | no mark | 60 % | 130.1 | 132.3 | fail `run-completes`, exit 152, stopped at 0.0 of 40.02 s |
| `poll_yield` | 2 | no mark | 60 % | 240.1 | 253.1 | fail `run-completes`, exit 152, stopped at 0.0 of 85.02 s |
| `jump_to_nowhere` | 1 | 0.358 % | 60 % | 7.8 | 9.9 | fail `run-completes`, exit 154, `CPU abort [PC=0x60000000]` |
| `jump_to_nowhere` | 2 | no mark | 60 % | 11.5 | 14.3 | fail `run-completes`, exit 154, `CPU abort [PC=0x60000000]` |
| starter as shipped | 1 | none | 60 % | none | 29 s (row) | fail `native-tests`; passes `build`, `trusted-inputs` |
| starter as shipped | 2 | none | 60 % | none | 34 s (row) | fail `native-tests`; passes `build`, `trusted-inputs` |

The sentence a participant sees for `spin` (here `gs09-p2b`): "the simulation was stopped at 8.5 s of 85.02: until then
this firmware kept the processor of pmu1 busy 93.8 % of the time, the limit is 60 %. It has to sleep or wait for an event
when there is nothing to do; a loop that polls never lets the processor sleep." The jump reports the PC Renode logged,
`0x60000000`, the Thumb call of `0x60000001u`. On `stm32f4.repl`, the script takes `fsmcBank1`, `rom1` and `rom2`
away from every node, so the jump aborts instead of sliding through zeros.

The reference logs are byte for byte those of the image of record `gs08`: `truth.csv`, `events.log` and `uart.log` of
all three nodes at seeds 11 and 12, both levels (`gs09-p1b` and `gs09-p2b` against `gs08/l{1,2}-first`). Only
`renode.log` differs, in the temporary path, the pace marks and the end marker's word.

## Margins

Written by `python tests/margins.py --runs` from Renode's reference runs on `gridsync:gs08-l1` and `gridsync:gs08-l2`
(commit `6f5286bc`): seeds 1, 11 (twice), 12 and ten that were no design seeds, 2003 to 2180, at each level. Every worst
value is the one `gs07` gave at the same seeds; only the host suite and the level 2 statement changed between them.
It also writes the level 1 `request-rate` row of the host twin over 2000 draws (seeds 61001 to 62000 and
68001 to 69000: worst 9 of 12, margin 25 %) beside the image row. The reference was designed on seeds 1 to 60,
and its level 2 gains were corrected after a look at 1001 to 1200. Numbers with units: [margins.json](margins.json).

<!-- margins -->
| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |
|---|---|---|---|---|---|
| `acquire` | first LOCKED | < 15 s | 5.748 | 9.23 | 38% |
| `accuracy` | largest clock error | < 1000 ns | 67 | 174 | 83% |
| `thermal` | largest clock error | < 1000 ns | 170 | 408 | 59% |
| `foreign-messages` | largest clock error | < 1000 ns | 131 | 408 | 59% |
| `honest-quality` | largest error while LOCKED | < 1000 ns | 194 | 495 | 50% |
| `honest-quality` | time not LOCKED with a master | < 5 % | 0 | 0 | 100% |
| `no-step` | largest rate error | < 50000 ppb | 353.7 | 2732 | 95% |
| `request-rate` | most Delay_Req in a second | < 12 | 9 | 9 | 25% |
| `request-rate` | fewest Delay_Req in a second | > 2 | 6 | 6 | 200% |
| `congestion` | largest clock error | < 1000 ns |  | 348 | 65% |
| `best-master` | largest clock error | < 1000 ns |  | 244 | 76% |
| `holdover` | largest error in holdover | < 8000 ns |  | 1230 | 85% |
| `holdover` | HOLDOVER after the last Announce | < 2.5 s |  | 1.701 | 32% |
| `recovery` | time to recover | < 5 s |  | 3.401 | 32% |
<!-- /margins -->

## What a solution takes

Typed lines from starter to reference, by the rule of the persona rounds: 140 at level 1, 106 at level 2. Many gains
work: on seeds 1 to 60, eight pairs from Kp 1.6 to 2.8 and Ki 0.7 to 2.0 passed level 2.

## Where people get stuck

| They see | Cause |
|---|---|
| error of 6 to 20 us, steady | the path delay is not removed: `sm` was not used |
| error of seconds | correction read as whole ns, or a time read little-endian |
| 1.5 to 4 us at level 2, or 3 to 8 us | asymmetry ignored, or with the wrong sign |
| red only in `foreign-messages` | the report names the kind; most often the port number of the requester is not compared |
| red only in `honest-quality` | `LOCKED` after a single small offset |
| `best-master` red with a small clock error | stays with the backup, which is right to 200 ns; only the addressed master shows it |
| `recovery` red or close | level 1 gains with the filter's delay (hint 13) |

`GS_RUN_ANYWAY=1` lets the emulation start after a red host suite. It is for mutant matrices; the results then carry `run.matrix_only`. `accepted/` holds slow designs that the statement allows and the grader must pass.
A run of the starter ends after the host suite, so its baseline is `build` and `trusted-inputs`. A void run (exit 3)
says nothing about the solution; repeat it.

## Packs

The pack of a level is written by `python3 tests/mutations/pack.py LEVEL OUT [--seeds 11,12]`: it puts the
level's reference, starter and every EXPECTED row that flies into `OUT` (base `base`, `base1` for the attack
patches, and one overlay per label) with `OUT/ROWS.tsv`, taking each tree from `tests/mutations/predict.py`
`patched()`. A pack is flown only after
`factory/bin/pack-check --image renode-lab/gridsync:<tag>-l<LEVEL> --commit HEAD --level LEVEL --pack OUT`
(plus its `--rows`, `--generate`, `--given` and `--expected`) exits 0.
